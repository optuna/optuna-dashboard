import type * as Optuna from "@optuna/types"
import type { Data } from "plotly.js-dist-min"
import { getFeasibleTrials } from "./trialFilter"

export function getParameterDistribution(
  study: Optuna.Study,
  objective: number,
  space: Optuna.SearchSpaceItem,
  percent: number
) {
  const sign = study.directions[objective] === "minimize" ? 1 : -1
  const { feasibleTrials } = getFeasibleTrials(study.trials, study)
  // Rank before looking up the parameter. A conditional parameter may be
  // entirely absent from the top trials, even if common in the study.
  const ranked = feasibleTrials
    .map((trial) => ({
      trial,
      score: sign * (trial.values?.[objective] ?? Number.NaN),
    }))
    .filter(({ score }) => Number.isFinite(score))
    .sort((a, b) => a.score - b.score)
  const cutoff = ranked[Math.ceil((ranked.length * percent) / 100) - 1]?.score
  const { distribution } = space
  const continuous =
    distribution.type === "FloatDistribution" && distribution.step === null
  const log = continuous && distribution.log
  const all: number[] = []
  const top: number[] = []
  let selected = 0
  for (const { trial, score } of ranked) {
    if (score <= cutoff) selected++
    const value = trial.params.find(
      (p) => p.name === space.name
    )?.param_internal_value
    if (value === undefined || !Number.isFinite(value) || (log && value <= 0))
      continue
    if (
      distribution.type === "CategoricalDistribution" &&
      distribution.choices?.[value] === undefined
    )
      continue
    const x = log ? Math.log10(value) : value
    all.push(x)
    if (score <= cutoff) top.push(x)
  }

  const counts = {
    eligible: ranked.length,
    selected,
    observed: all.length,
    observedTop: top.length,
  }
  const series = [
    { name: "All", values: all },
    { name: `Top ${percent}%`, values: top },
  ].filter(({ values }) => values.length)
  const traces: Data[] = []
  if (!continuous) {
    const keys = [...new Set(all)].sort((a, b) => a - b)
    const labels = keys.map((k) => {
      if (distribution.type !== "CategoricalDistribution") return String(k)
      // Journal entries can carry raw choices instead of serialized choices.
      const choice = distribution.choices[k]
      return String(
        choice !== null && typeof choice === "object" ? choice.value : choice
      )
    })
    // Plotly merges equal category labels, including 1 and "1".
    const x =
      new Set(labels).size === labels.length
        ? labels
        : labels.map((label, i) => `[${keys[i]}] ${label}`)
    for (const { name, values } of series) {
      const freq = new Map<number, number>()
      for (const value of values) {
        freq.set(value, (freq.get(value) ?? 0) + 1)
      }
      const y = keys.map((k) => (freq.get(k) ?? 0) / values.length)
      traces.push({ type: "bar", x, y, name })
    }
    return { ...counts, traces, discrete: true, log, note: "" }
  }

  // Use the same normal-reference bandwidth for both Gaussian KDEs.
  // Values from a log distribution are smoothed in log10 space.
  const mean = all.reduce((a, b) => a + b, 0) / all.length
  const ss = all.reduce((s, v) => s + (v - mean) ** 2, 0)
  const h = 1.06 * Math.sqrt(ss / (all.length - 1)) * all.length ** -0.2
  let note = ""
  if (
    all.length > 0 &&
    (!Number.isFinite(h) || h <= 0 || all.every((v) => v === all[0]))
  ) {
    note = "Density needs at least two distinct values."
  } else if (all.length > 0) {
    const lo = all.reduce((a, b) => Math.min(a, b)) - 3 * h
    const hi = all.reduce((a, b) => Math.max(a, b)) + 3 * h
    const x = Array.from({ length: 151 }, (_, i) => lo + (hi - lo) * (i / 150))
    for (const { name, values } of series) {
      if (values.every((v) => v === values[0])) {
        note = `${name} has only one distinct value. Its density is hidden.`
        continue
      }
      const scale = 1 / (values.length * h * Math.sqrt(2 * Math.PI))
      const y = x.map((point) => {
        let sum = 0
        for (const v of values) {
          sum += Math.exp(-0.5 * ((point - v) / h) ** 2)
        }
        return sum * scale
      })
      traces.push({ type: "scatter", mode: "lines", x, y, name })
    }
  }
  return { ...counts, traces, discrete: false, log, note }
}
