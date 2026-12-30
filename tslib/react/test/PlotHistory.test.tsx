import * as Optuna from "@optuna/types"
import { act, fireEvent, render, screen } from "@testing-library/react"
import React from "react"
import { describe, expect, test, vi } from "vitest"
import { PlotHistory } from "../src/components/PlotHistory"

describe("PlotHistory Tests", async () => {
  const setup = ({
    study,
    dataTestId,
  }: { study: Optuna.Study; dataTestId: string }) => {
    const Wrapper = ({
      dataTestId,
      children,
    }: {
      dataTestId: string
      children: React.ReactNode
    }) => <div data-testid={dataTestId}>{children}</div>
    return render(
      <Wrapper dataTestId={dataTestId}>
        <PlotHistory studies={[study]} />
      </Wrapper>
    )
  }

  test("clicking a dated marker opens the originating study and trial", async () => {
    const study = window.mockStudies.find((s) => s.name === "single-objective")!
    const studies = [
      study,
      { ...study, id: study.id + 100, name: "another study" },
    ]
    const router = vi.fn()
    await act(async () => {
      render(
        <PlotHistory
          studies={studies}
          selectedTrials={[1]}
          router={router}
          linkURL={(id, number) => `/studies/${id}/${number}`}
        />
      )
    })
    await act(async () => {
      fireEvent.click(screen.getByLabelText("Datetime complete"))
    })
    type Trace = {
      name: string
      mode: string
      x: Date[]
      customdata?: number[][]
    }
    const plot = document.getElementById("plot-history") as HTMLElement & {
      data: Trace[]
      emit: (event: string, payload: unknown) => void
    }
    const click = (curveNumber: number) => {
      const data = plot.data[curveNumber]
      const point = {
        data,
        curveNumber,
        x: data.x[0],
        customdata: data.customdata?.[0],
      }
      plot.emit("plotly_click", { points: [point] })
    }
    const marker = plot.data.findIndex(
      (d) =>
        d.mode === "markers" &&
        d.name.endsWith("of another study") &&
        d.x.length === 1
    )
    expect(marker).toBeGreaterThanOrEqual(0)
    click(marker)
    expect(router).toHaveBeenCalledWith(`/studies/${studies[1].id}/1`)
    click(plot.data.findIndex((d) => d.mode === "lines"))
    expect(router).toHaveBeenCalledTimes(1)
  })

  for (const study of window.mockStudies) {
    test(`PlotHistory (study name: ${study.name})`, async () => {
      await act(async () => {
        setup({ study, dataTestId: `plot-history-${study.id}` })
      })
      expect(screen.getByTestId(`plot-history-${study.id}`)).toBeInTheDocument()
    })
  }
})
