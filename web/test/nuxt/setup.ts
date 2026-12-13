import { vi } from 'vitest'
import { defineComponent } from 'vue'

// unovis's tooltips position themselves on a 500 ms throttle that unmounting doesn't cancel.
// When a test file ends within that window, the timer outlives the DOM environment and throws
// "document is not defined", failing the run at random. No test needs the tooltip, so replace
// it, and the crosshair too: the chart gives a crosshair without a tooltip one of its own.
vi.mock('@unovis/vue', async (importOriginal) => {
  const unovis = await importOriginal<typeof import('@unovis/vue')>()
  const stub = (name: string) => defineComponent({ name, render: () => null })
  return { ...unovis, VisTooltip: stub('VisTooltip'), VisCrosshair: stub('VisCrosshair') }
})
