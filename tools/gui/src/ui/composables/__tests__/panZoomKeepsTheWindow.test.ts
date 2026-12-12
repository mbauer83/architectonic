// @vitest-environment jsdom
//
// A picture drawn again over the one on screen leaves the reader's window where it is. The page reads
// its diagram again after every write the server completes, whoever made it; framing each new picture
// afresh put the reader back at the opening framing, and took the overview away with the zoom.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, ref } from 'vue'
import { useFittedPanZoom } from '../useFittedPanZoom'

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

const picture = (width: number) => `<svg viewBox="0 0 ${width} 300"><rect width="${width}" height="300"/></svg>`

const mount = () => {
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  const container = document.createElement('div')
  vi.spyOn(container, 'getBoundingClientRect').mockReturnValue({ width: 800, height: 600 } as DOMRect)
  const wrapper = document.createElement('div')
  wrapper.innerHTML = picture(400)
  let api!: ReturnType<typeof useFittedPanZoom>
  createApp(defineComponent({
    setup() { api = useFittedPanZoom(ref(container), ref(wrapper)); return () => null },
  })).mount(document.createElement('div'))
  return { api, wrapper }
}
const window = (api: ReturnType<typeof useFittedPanZoom>) => ({ scale: api.scale.value, tx: api.tx.value, ty: api.ty.value })

describe('a picture drawn again over the one on screen', () => {
  it('leaves a window the reader moved where it is, and sizes the new picture to its zoom', async () => {
    const { api, wrapper } = mount()
    await api.framePicture(false)
    api.zoomBy(3)
    api.panBy(0.25, 0.1)
    const moved = window(api)
    expect(api.isTransformed.value).toBe(true)

    wrapper.innerHTML = picture(520)
    await api.framePicture(true)

    expect(window(api)).toEqual(moved)
    expect(wrapper.querySelector('svg')!.getAttribute('width')).toBe(`${Math.round(520 * moved.scale)}px`)
  })

  it('returns, on Reset view, to the framing of the picture now drawn', async () => {
    const { api, wrapper } = mount()
    await api.framePicture(false)
    api.zoomBy(3)

    wrapper.innerHTML = picture(1600)
    await api.framePicture(true)
    api.resetView()

    expect(api.isTransformed.value).toBe(false)
    expect(api.scale.value).toBeLessThanOrEqual(800 / 1600)
  })

  it('is framed again while the window is still at the opening framing', async () => {
    const { api, wrapper } = mount()
    await api.framePicture(false)
    const opening = window(api)

    wrapper.innerHTML = picture(1600)
    await api.framePicture(true)

    expect(api.isTransformed.value).toBe(false)
    expect(window(api)).not.toEqual(opening)
  })
})

describe('a picture that arrives where there was none', () => {
  it('is framed as it opens, whatever the window was', async () => {
    const { api, wrapper } = mount()
    await api.framePicture(false)
    api.zoomBy(3)

    wrapper.innerHTML = picture(1600)
    await api.framePicture(false)

    expect(api.isTransformed.value).toBe(false)
  })
})
