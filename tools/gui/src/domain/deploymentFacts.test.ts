import { describe, expect, it } from 'vitest'
import { deploymentFacts } from './deploymentFacts'

const SETTINGS = {
  mode: 'required' as const, transport: 'http' as const, public_origin: 'http://arch.example:8000',
  client_address_header: 'X-Forwarded-For', client_networks: [], trusted_proxies: ['10.0.0.1'],
  session_idle_seconds: 1800, session_absolute_seconds: 43200, login_failure_limit: 10, login_lock_seconds: 900,
  password_login: 'everyone' as const, initial_password_allowed: false, token_default_days: 30, token_max_days: 90, mail_configured: false,
  mcp_oauth: true, sso: null,
}

describe('the deployment as rows', () => {
  it('says what holds, each with the setting that decides it', () => {
    const facts = deploymentFacts(SETTINGS, '10.20.4.17')
    const row = (label: string) => facts.find((fact) => fact.label === label)

    expect(row('Transport')).toEqual({ label: 'Transport', value: 'Not encrypted (HTTP)', setting: 'auth.transport' })
    expect(row('Session')?.value).toBe('ends after 30 min idle, 12 h at most')
    expect(row('E-mail')?.value).toContain('shown to the administrator')
    expect(row('Clock leeway')).toBeUndefined()
    expect(row('Your address, as seen')?.value).toBe('10.20.4.17 (from X-Forwarded-For when a trusted proxy sends it)')
    expect(deploymentFacts({ ...SETTINGS, trusted_proxies: [] }, '127.0.0.1').find((fact) => fact.label === 'Your address, as seen')?.value)
      .toBe("127.0.0.1 (the connection's own address: no proxy is trusted)")
    expect(facts.every((fact) => fact.setting.length > 0)).toBe(true)
  })
})
