import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { recordCapture, withCapture, type CaptureProvenance, type ManifestEntry } from './manifest'

const provenance = (testName: string): CaptureProvenance => ({
  test_name: testName, artifact_ids: [], synthetic_augmentation: false,
})

const entry = (fileName: string, sha256 = 'a'.repeat(64)): ManifestEntry => ({
  ...provenance(`shoot ${fileName}`),
  viewpoint_slug: null,
  parameters: {},
  viewport: { width: 1440, height: 900, device_scale_factor: 2 },
  capture_tool_version: 'Playwright 0.0.0',
  output_path: `docs/media/${fileName}`,
  sha256,
})

const paths = (entries: readonly ManifestEntry[]): string[] => entries.map((item) => item.output_path)

describe('withCapture', () => {
  it('keeps what other runs recorded, beside the new record', () => {
    const merged = withCapture([entry('a.png'), entry('c.png')], entry('b.png'), new Set(['a.png', 'b.png', 'c.png']))

    expect(paths(merged)).toEqual(['docs/media/a.png', 'docs/media/b.png', 'docs/media/c.png'])
  })

  it('replaces the record of a figure that is shot again', () => {
    const merged = withCapture([entry('a.png', '1'.repeat(64))], entry('a.png', '2'.repeat(64)), new Set(['a.png']))

    expect(merged).toEqual([entry('a.png', '2'.repeat(64))])
  })

  it('drops the record of a figure that is no longer there', () => {
    const merged = withCapture([entry('gone.png'), entry('kept.png')], entry('new.png'), new Set(['kept.png', 'new.png']))

    expect(paths(merged)).toEqual(['docs/media/kept.png', 'docs/media/new.png'])
  })
})

describe('recordCapture', () => {
  let mediaDir: string
  const shoot = (fileName: string, bytes: string, testName = `shoot ${fileName}`): void => {
    fs.writeFileSync(path.join(mediaDir, fileName), bytes)
    recordCapture(mediaDir, fileName, provenance(testName), 'Playwright 0.0.0')
  }
  const manifest = (): ManifestEntry[] =>
    JSON.parse(fs.readFileSync(path.join(mediaDir, 'manifest.json'), 'utf8')) as ManifestEntry[]

  beforeEach(() => { mediaDir = fs.mkdtempSync(path.join(os.tmpdir(), 'arch-manifest-')) })
  afterEach(() => { fs.rmSync(mediaDir, { recursive: true, force: true }) })

  it('starts a manifest where there is none', () => {
    shoot('first.png', 'one')

    expect(paths(manifest())).toEqual(['docs/media/first.png'])
  })

  it('composes two runs into one manifest, whichever runs second', () => {
    // Each call reads the file as it stands, as a second process would: nothing is remembered between them.
    shoot('single-user.png', 'one')
    shoot('accounts.png', 'two')
    shoot('single-user.png', 'one')

    expect(paths(manifest())).toEqual(['docs/media/accounts.png', 'docs/media/single-user.png'])
  })

  it('leaves every other record as it was when one figure is shot alone', () => {
    shoot('a.png', 'one')
    const [before] = manifest()
    shoot('b.png', 'two')

    shoot('b.png', 'three', 'shot again')

    const after = manifest()
    expect(after.find((item) => item.output_path === 'docs/media/a.png')).toEqual(before)
    expect(after.find((item) => item.output_path === 'docs/media/b.png')?.test_name).toBe('shot again')
  })

  it('records the digest of the bytes on disk', () => {
    shoot('a.png', 'abc')

    expect(manifest()[0]?.sha256).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
  })

  it('forgets a figure that was removed', () => {
    shoot('a.png', 'one')
    fs.rmSync(path.join(mediaDir, 'a.png'))

    shoot('b.png', 'two')

    expect(paths(manifest())).toEqual(['docs/media/b.png'])
  })
})
