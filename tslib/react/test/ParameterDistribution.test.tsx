import type * as Optuna from "@optuna/types"
import { act, fireEvent, render, screen } from "@testing-library/react"
import * as plotly from "plotly.js-dist-min"
import { describe, expect, test, vi } from "vitest"
import { PlotSlice } from "../src/components/PlotSlice"
import { getParameterDistribution } from "../src/utils/parameterDistribution"

vi.mock("plotly.js-dist-min", () => ({ react: vi.fn(async () => {}) }))

const space: Optuna.SearchSpaceItem = {
  name: "lr",
  distribution: {
    type: "FloatDistribution",
    low: 0.001,
    high: 1,
    step: null,
    log: true,
  },
}

const makeStudy = (xs: (number | null)[]): Optuna.Study => ({
  name: "example",
  id: 1,
  directions: ["maximize"],
  union_search_space: [space],
  intersection_search_space: [],
  union_user_attrs: [],
  trials: xs.map((x, i) => ({
    number: i,
    trial_id: i,
    study_id: 1,
    state: "Complete",
    values: [i],
    constraints: [],
    intermediate_values: [],
    user_attrs: [],
    params:
      x === null
        ? []
        : [
            {
              name: "lr",
              param_internal_value: x,
              param_external_value: String(x),
              param_external_type: "float",
              distribution: space.distribution,
            },
          ],
  })),
})

describe("Parameter distribution", () => {
  test("ranks before parameter lookup and includes cutoff ties", () => {
    const study = makeStudy([0.01, 0.1, null, null])
    study.trials[2].values = [3]
    expect(getParameterDistribution(study, 0, space, 25)).toMatchObject({
      eligible: 4,
      selected: 2,
      observed: 2,
      observedTop: 0,
    })
    study.directions = ["minimize"]
    expect(getParameterDistribution(study, 0, space, 25)).toMatchObject({
      selected: 1,
      observedTop: 1,
    })
  })

  test("ignores pruned, infeasible and non-finite objectives", () => {
    const study = makeStudy([0.1, 0.2, 0.3, 0.4, 0.5])
    study.trials[1].state = "Pruned"
    study.trials[2].constraints = [1]
    study.trials[3].values = [Number.NaN]
    study.trials[4].values = [Infinity]
    const result = getParameterDistribution(study, 0, space, 100)
    expect(result).toMatchObject({ eligible: 1, selected: 1, traces: [] })
    expect(result.note).toContain("distinct")
    study.trials[0].state = "Fail"
    expect(getParameterDistribution(study, 0, space, 20)).toMatchObject({
      eligible: 0,
      selected: 0,
      traces: [],
    })
  })

  test("compares normalized densities on a shared log10 grid", () => {
    const study = makeStudy([0.001, 0.01, 0.1, 1])
    const { traces } = getParameterDistribution(study, 0, space, 50)
    expect(traces).toHaveLength(2)
    const [all, top] = traces as { x: number[]; y: number[] }[]
    expect(top.x).toEqual(all.x)
    for (const { x, y } of [all, top]) {
      const area = y.reduce((sum, v) => sum + v, 0) * (x[1] - x[0])
      expect(area).toBeCloseTo(1, 2)
    }
    expect((all.x[0] + all.x[all.x.length - 1]) / 2).toBeCloseTo(-1.5)
    expect(top.x[top.y.indexOf(Math.max(...top.y))]).toBeCloseTo(-0.5, 1)
  })

  test("reports proportions for discrete parameters and the selected objective", () => {
    const study = makeStudy([0, 1, 0, 0])
    study.directions.push("minimize")
    for (const trial of study.trials)
      trial.values = [trial.number, trial.number]
    const category: Optuna.SearchSpaceItem = {
      name: "lr",
      distribution: {
        type: "CategoricalDistribution",
        choices: ["a", "b"].map((value) => ({ pytype: "str", value })),
      },
    }
    const result = getParameterDistribution(study, 1, category, 50)
    expect(result.traces).toMatchObject([
      { type: "bar", x: ["a", "b"], y: [0.75, 0.25] },
      { type: "bar", x: ["a", "b"], y: [0.5, 0.5] },
    ])
  })

  test("keeps same-label choices separate and skips unknown indices after ranking", () => {
    const study = makeStudy([0, 1, 1, 3])
    const category: Optuna.SearchSpaceItem = {
      name: "lr",
      distribution: {
        type: "CategoricalDistribution",
        choices: [
          { pytype: "int", value: "1" },
          { pytype: "str", value: "1" },
        ],
      },
    }
    expect(getParameterDistribution(study, 0, category, 25)).toMatchObject({
      selected: 1,
      observed: 3,
      observedTop: 0,
      traces: [{ x: ["[0] 1", "[1] 1"], y: [1 / 3, 2 / 3] }],
    })
  })

  test("accepts raw categorical choices from journal studies", () => {
    const study = makeStudy([0, 1, 2])
    const category: Optuna.SearchSpaceItem = {
      name: "lr",
      distribution: {
        type: "CategoricalDistribution",
        choices: JSON.parse('[false,null,"adam"]'),
      },
    }
    const result = getParameterDistribution(study, 0, category, 100)
    expect(result.traces[0]).toMatchObject({ x: ["false", "null", "adam"] })
  })

  test("switches between scatter and distribution and updates the threshold", async () => {
    await act(async () => {
      render(<PlotSlice study={makeStudy([0.001, 0.01, 0.1, 1, null])} />)
    })
    const toggle = screen.getByLabelText("Parameter distribution")
    await act(async () => {
      fireEvent.click(toggle)
    })
    expect(
      screen.getByText(/No top trials contain this parameter/)
    ).toBeInTheDocument()
    await act(async () => {
      fireEvent.change(screen.getByRole("slider"), { target: { value: "60" } })
    })
    expect(screen.getByText(/2\/3 in the top group/)).toBeInTheDocument()
    expect(vi.mocked(plotly.react).mock.lastCall?.[1]).toMatchObject([
      { name: "All", mode: "lines" },
      { name: "Top 60%", mode: "lines" },
    ])
    await act(async () => {
      fireEvent.click(toggle)
    })
    expect(screen.queryByRole("slider")).not.toBeInTheDocument()
    expect(vi.mocked(plotly.react).mock.lastCall?.[1]).toMatchObject([
      { mode: "markers" },
      { mode: "markers" },
    ])
  })
})
