// @vitest-environment jsdom
//
// The GRC wizard names a risk's owner by registering an `accountable-to` reference. A refusal is the
// server's error envelope (`detail.message`); the wizard used to read a top-level `error` key the server
// no longer sends, so every refusal read as a bare status.

import { afterEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useGrcWizardData } from '../useGrcWizardData'
import type { AssuranceNode } from '../../views/AssuranceGrcWizard.helpers'

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })
const risk: AssuranceNode = { node_id: 'RSK@1', node_type: 'risk', name: 'Data loss', attributes_json: '{}' }

const wizardAnswering = (...answers: Response[]) => {
  const fetched = vi.fn<(address: string, init?: RequestInit) => Promise<Response>>()
  for (const answer of answers) fetched.mockResolvedValueOnce(answer)
  fetched.mockResolvedValue(json(404, {}))
  vi.stubGlobal('fetch', fetched)
  const data = useGrcWizardData(ref('ANA@1'), ref('risks'))
  data.ownerInput['RSK@1'] = 'ACT@1.owner'
  return { data, fetched }
}

afterEach(() => { vi.unstubAllGlobals() })

describe('naming a risk owner', () => {
  it('shows the server\'s refusal in its own words', async () => {
    const { data } = wizardAnswering(json(403, {
      detail: { code: 'forbidden', message: 'This node is above your clearance.', request_id: 'r1' },
    }))

    await data.assignOwner(risk)

    expect(data.error).toBe('This node is above your clearance.')
    expect(data.ownerInput['RSK@1']).toBe('ACT@1.owner')
  })

  it('registers the accountable reference and clears the input', async () => {
    const { data, fetched } = wizardAnswering(json(201, {
      assurance_node_id: 'RSK@1', arch_artifact_id: 'ACT@1.owner', ref_type: 'accountable-to',
      status: 'registered', verification_findings: null,
    }))

    await data.assignOwner(risk)

    expect(data.error).toBeNull()
    expect(data.ownerInput['RSK@1']).toBe('')
    const [address, init] = fetched.mock.calls[0] ?? []
    expect(String(address)).toContain('/api/assurance/arch-refs')
    expect(typeof init?.body).toBe('string')
    expect(JSON.parse(typeof init?.body === 'string' ? init.body : '')).toEqual({
      assurance_node_id: 'RSK@1', arch_artifact_id: 'ACT@1.owner', ref_type: 'accountable-to',
    })
  })
})
