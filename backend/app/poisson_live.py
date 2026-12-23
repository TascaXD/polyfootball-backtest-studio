"""Reconstrução probabilística; parâmetros e preços devem ser identificados como modelo."""

import re

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import poisson, skellam


def _scalar_or_array(value):
    result = np.asarray(value, dtype=float)
    return float(result) if result.ndim == 0 else result


def fit_lambdas(odd_home, odd_draw, odd_away):
    """Ajusta Poisson independentes à distribuição 1X2 de fechamento sem vig.

    Aceita odds escalares ou arrays broadcastáveis. O ajuste é de mínimos quadrados
    em probabilidades, portanto não pressupõe que toda trinca 1X2 tenha solução exata.
    """
    odds = np.stack(np.broadcast_arrays(odd_home, odd_draw, odd_away), axis=-1).astype(float)
    if not np.all(np.isfinite(odds) & (odds > 1)):
        raise ValueError("Odds decimais inválidas")
    implied = 1 / odds
    probabilities = implied / implied.sum(axis=-1, keepdims=True)

    def fit_one(target):
        def residual(rates):
            home, away = rates
            predicted = np.array(
                [
                    skellam.sf(0, home, away),
                    skellam.pmf(0, home, away),
                    skellam.cdf(-1, home, away),
                ]
            )
            return predicted - target

        result = least_squares(
            residual, [1.4, 1.0], bounds=(1e-7, 50.0), ftol=1e-12, xtol=1e-12, gtol=1e-12
        )
        if not result.success or not np.all(np.isfinite(result.x)):
            raise ValueError("Falha no ajuste de gols esperados")
        return result.x

    fitted = np.empty(probabilities.shape[:-1] + (2,))
    for index in np.ndindex(probabilities.shape[:-1]):
        fitted[index] = fit_one(probabilities[index])
    return _scalar_or_array(fitted[..., 0]), _scalar_or_array(fitted[..., 1])


def _result_probabilities(home, away, target):
    """Probabilidades de superar, igualar ou ficar abaixo da diferença alvo."""
    # Skellam exige duas taxas positivas. Os limites de zero gols futuros têm
    # distribuição Poisson unilateral ou resultado determinístico.
    home_positive = np.where(home > 0, home, 1)
    away_positive = np.where(away > 0, away, 1)
    win = skellam.sf(target, home_positive, away_positive)
    draw = skellam.pmf(target, home_positive, away_positive)
    loss = skellam.cdf(target - 1, home_positive, away_positive)
    away_zero = away == 0
    win = np.where(away_zero, poisson.sf(target, home), win)
    draw = np.where(away_zero, poisson.pmf(target, home), draw)
    loss = np.where(away_zero, poisson.cdf(target - 1, home), loss)
    home_zero = home == 0
    win = np.where(home_zero, poisson.cdf(-target - 1, away), win)
    draw = np.where(home_zero, poisson.pmf(-target, away), draw)
    loss = np.where(home_zero, poisson.sf(-target, away), loss)
    return win, draw, loss


def live_price(
    market,
    lambda_h,
    lambda_a,
    minute,
    score_h=0,
    score_a=0,
    *,
    second_half_share=0.55,
    red_h=0,
    red_a=0,
    red_card_factor=1.0,
):
    """Probabilidade de um resultado dada a informação disponível até o minuto.

    A curva tem duas intensidades constantes por tempo; a fração de gols esperados
    no segundo tempo e o multiplicador por cartão da equipe são calibráveis.
    A resolução é em tempo regulamentar aproximado (sem acréscimos ou prorrogação).
    """
    h, a, t, sh, sa, rh, ra = np.broadcast_arrays(
        *(
            np.asarray(v, dtype=float)
            for v in (lambda_h, lambda_a, minute, score_h, score_a, red_h, red_a)
        )
    )
    first_half_share = 1 - second_half_share
    if not (0 <= second_half_share <= 1 and 0 < red_card_factor <= 1):
        raise ValueError("Parâmetro de calibração inválido")
    if not all(np.all(np.isfinite(v) & (v >= 0)) for v in (h, a, t, sh, sa, rh, ra)):
        raise ValueError("Estado de jogo ou taxas inválidos")
    if np.any(t > 90) or any(np.any(v != np.floor(v)) for v in (sh, sa, rh, ra)):
        raise ValueError("Estado de jogo inválido")
    market = market.upper()
    totals = re.fullmatch(r"(OVER|UNDER|OU)_(\d+)_(\d+)(?:_(HT|FT))?", market)
    first_remaining = first_half_share * np.maximum(0, 45 - t) / 45
    if totals and totals[4] == "HT":
        if np.any(t > 45):
            raise ValueError("Mercado HT exige estado do primeiro tempo")
        remaining = first_remaining
    else:
        second_remaining = second_half_share * np.minimum(45, 90 - t) / 45
        remaining = first_remaining + second_remaining

    home = h * remaining * red_card_factor**rh
    away = a * remaining * red_card_factor**ra
    if totals:
        line = float(f"{totals[2]}.{totals[3]}")
        if line % 1 != 0.5:
            raise ValueError("Somente linhas de meio gol são binárias sem empate da aposta")
        required = np.floor(line) - sh - sa
        result = (
            poisson.cdf(required, home + away)
            if totals[1] == "UNDER"
            else (poisson.sf(required, home + away))
        )
    elif market.removeprefix("MATCH_ODDS_") in ("HOME", "DRAW", "AWAY"):
        win, draw, loss = _result_probabilities(home, away, sa - sh)
        result = {"HOME": win, "DRAW": draw, "AWAY": loss}[market.removeprefix("MATCH_ODDS_")]
    else:
        raise ValueError(f"Mercado desconhecido: {market}")
    return _scalar_or_array(np.clip(result, 0, 1))
