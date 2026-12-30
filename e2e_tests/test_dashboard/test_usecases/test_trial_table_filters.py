import optuna
from optuna.distributions import CategoricalDistribution, FloatDistribution, IntDistribution
from playwright.sync_api import expect, Locator, Page
import pytest

from ...test_server import make_test_server


def test_discrete_trial_table_filters(page: Page, request: pytest.FixtureRequest) -> None:
    storage = optuna.storages.InMemoryStorage()
    study = optuna.create_study(storage=storage, study_name="discrete parameters")
    distributions = {
        "family": CategoricalDistribution(["oak", "pine"]),
        "depth": IntDistribution(2, 100, step=2),
        "rate": FloatDistribution(0.25, 1.0, step=0.25),
        "continuous": FloatDistribution(0.0, 1.0),
    }
    for number, params in enumerate(
        [
            {"family": "oak", "depth": 2, "rate": 0.25, "continuous": 0.11},
            {"family": "pine", "depth": 4, "rate": 0.50, "continuous": 0.17},
            {"family": "oak", "depth": 10, "rate": 1.0, "continuous": 0.43},
            {"family": "pine"},
        ]
    ):
        study.add_trial(
            optuna.trial.create_trial(
                params=params,
                distributions={name: distributions[name] for name in params},
                value=number + 1.0,
            )
        )

    url = make_test_server(request, storage)
    page.goto(f"{url}/studies/{study._study_id}/smartSelection")
    table = page.get_by_role("table", name="simple table")
    numbers = table.locator("tbody tr td:first-child")
    expect(numbers).to_have_text(["0", "1", "2", "3"])

    def filter_button(param: str) -> Locator:
        return (
            table.locator("th")
            .filter(has_text=f"Param {param}")
            .locator('button:has([data-testid="FilterListIcon"])')
        )

    def exclude(param: str, value: str) -> None:
        filter_button(param).click()
        page.get_by_role("menuitem", name=value, exact=True).click()
        page.keyboard.press("Escape")

    expect(filter_button("continuous")).to_have_count(0)
    exclude("family", "oak")
    expect(numbers).to_have_text(["1", "3"])
    exclude("family", "oak")
    expect(numbers).to_have_text(["0", "1", "2", "3"])

    exclude("depth", "4")
    expect(numbers).to_have_text(["0", "2", "3"])
    exclude("rate", "0.25")
    expect(numbers).to_have_text(["2", "3"])
    exclude("depth", "(missing value)")
    expect(numbers).to_have_text(["2"])
