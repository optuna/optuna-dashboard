import optuna
from playwright.sync_api import Page, expect
import pytest

from ...test_server import make_test_server


def make_test_storage() -> optuna.storages.InMemoryStorage:
    storage = optuna.storages.InMemoryStorage()
    sampler = optuna.samplers.RandomSampler(seed=0)

    study = optuna.create_study(study_name="single", storage=storage, sampler=sampler)

    def objective_single(trial: optuna.Trial) -> float:
        x1 = trial.suggest_float("x1", 0, 10)
        x2 = trial.suggest_float("x2", 0, 10)
        return (x1 - 2) ** 2 + (x2 - 5) ** 2

    study.optimize(objective_single, n_trials=50)

    return storage


@pytest.fixture
def storage() -> optuna.storages.InMemoryStorage:
    storage = make_test_storage()
    return storage


@pytest.fixture
def server_url(request: pytest.FixtureRequest, storage: optuna.storages.InMemoryStorage) -> str:
    return make_test_server(request, storage)


def test_history_xaxis_click(
    page: Page,
    storage: optuna.storages.InMemoryStorage,
    server_url: str,
) -> None:
    summaries = optuna.get_all_study_summaries(storage)
    study_id = summaries[0]._study_id
    study_name = summaries[0].study_name
    url = f"{server_url}/studies/{study_id}"

    page.goto(url)

    page.get_by_label("Datetime start").check()
    element = page.query_selector(".MuiTypography-body1")
    assert element is not None
    title = element.text_content()
    assert title is not None
    assert study_name in title

    page.get_by_label("Datetime complete").check()
    element = page.query_selector(".MuiTypography-body1")
    assert element is not None
    title = element.text_content()
    assert title is not None
    assert study_name in title

    page.get_by_label("Number").check()
    element = page.query_selector(".MuiTypography-body1")
    assert element is not None
    title = element.text_content()
    assert title is not None
    assert study_name in title


def test_history_toggles_are_kept_per_study_when_switching_tabs(
    page: Page, request: pytest.FixtureRequest
) -> None:
    storage = optuna.storages.InMemoryStorage()
    study_ids = []
    for name in ("one", "two"):
        study = optuna.create_study(study_name=name, storage=storage)
        study.add_trial(optuna.trial.create_trial(value=2, intermediate_values={0: 3}))
        study.add_trial(
            optuna.trial.create_trial(
                state=optuna.trial.TrialState.PRUNED, intermediate_values={0: 4}
            )
        )
        study_ids.append(study._study_id)

    server_url = make_test_server(request, storage)
    page.goto(f"{server_url}/studies/{study_ids[0]}")
    log = page.get_by_label("Log y scale")
    pruned = page.get_by_label("Include PRUNED trials")
    expect(pruned).to_be_enabled()
    log.check()
    pruned.uncheck()

    page.locator(f'a[href$="/studies/{study_ids[0]}/analytics"]').click()
    page.go_back()
    expect(log).to_be_checked()
    expect(pruned).not_to_be_checked()
    page.go_forward()
    page.locator(f'a[href$="/studies/{study_ids[0]}"]').click()
    expect(log).to_be_checked()
    expect(pruned).not_to_be_checked()

    page.get_by_title("Return to the top page").click()
    page.locator(f'a[href$="/studies/{study_ids[1]}"]').click()
    expect(pruned).to_be_enabled()
    expect(log).not_to_be_checked()
    expect(pruned).to_be_checked()
