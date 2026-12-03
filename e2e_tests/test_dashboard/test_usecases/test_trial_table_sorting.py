import optuna
from optuna.distributions import CategoricalDistribution, FloatDistribution, IntDistribution
from playwright.sync_api import expect, Page
import pytest

from ...test_server import make_test_server


def test_trial_table_sorts_missing_values_last(page: Page, request: pytest.FixtureRequest) -> None:
    storage = optuna.storages.InMemoryStorage()
    study = optuna.create_study(storage=storage)
    distributions = {
        "depth": IntDistribution(-10, 10),
        "rate": FloatDistribution(-2.0, 2.0),
        "family": CategoricalDistribution(["oak", "pine"]),
    }
    rows = [
        ({"depth": 10, "rate": 1.5, "family": "oak"}, {"score": 10, "label": "first"}),
        ({"depth": -2, "rate": -0.25, "family": "pine"}, {"score": -2, "label": "second"}),
        ({}, {}),
        ({"depth": 0, "rate": 0.0, "family": "oak"}, {"score": 0}),
        ({"depth": 2, "rate": 0.25, "family": "pine"}, {"score": 2}),
    ]
    for index, (params, attrs) in enumerate(rows):
        study.add_trial(
            optuna.trial.create_trial(
                params=params,
                distributions={name: distributions[name] for name in params},
                user_attrs=attrs,
                value=float(index),
            )
        )

    url = make_test_server(request, storage)
    page.goto(f"{url}/studies/{study._study_id}/smartSelection")
    table = page.get_by_role("table", name="simple table")
    trial_numbers = table.locator("tbody tr td:first-child")
    expect(trial_numbers).to_have_text(["0", "1", "2", "3", "4"])

    for header in ("Param depth", "Param rate", "UserAttribute score"):
        sort = table.locator("th").filter(has_text=header).locator(".MuiTableSortLabel-root")
        sort.click()
        expect(trial_numbers).to_have_text(["1", "3", "4", "0", "2"])
        sort.click()
        expect(trial_numbers).to_have_text(["0", "4", "3", "1", "2"])
        sort.click()
        expect(trial_numbers).to_have_text(["0", "1", "2", "3", "4"])

    category = table.locator("th").filter(has_text="Param family")
    expect(category.locator(".MuiTableSortLabel-root")).to_have_count(0)
    category.locator('button:has([data-testid="FilterListIcon"])').click()
    page.get_by_role("menuitem", name="(missing value)", exact=True).click()
    page.keyboard.press("Escape")
    expect(trial_numbers).to_have_text(["0", "1", "3", "4"])
