import type { DeploymentAccess } from './schemas/accessAdministration'

/**
 * The deployment's sign-in and network settings as rows a system administrator reads: what holds, in
 * words, and the setting in the settings file that says so — read only, because the page does not write
 * the server's configuration.
 */

export interface DeploymentFact {
  readonly label: string
  readonly value: string
  /** The setting that decides it, as the settings file names it. */
  readonly setting: string
}

const minutes = (seconds: number): string => {
  if (seconds % 3600 === 0) return `${seconds / 3600} h`
  return `${Math.round(seconds / 60)} min`
}
const list = (values: readonly string[], none: string): string => (values.length === 0 ? none : values.join(', '))

export const deploymentFacts = (
  settings: DeploymentAccess, observedAddress: string | null,
): readonly DeploymentFact[] => [
  { label: 'Transport', setting: 'auth.transport',
    value: settings.transport === 'http' ? 'Not encrypted (HTTP)' : 'Encrypted (HTTPS)' },
  { label: 'Public origin', setting: 'auth.public_origin', value: settings.public_origin ?? 'not set' },
  { label: 'Your address, as seen', setting: 'auth.client_address_header',
    value: `${observedAddress ?? 'unknown'} (${settings.trusted_proxies.length === 0
      ? 'the connection\'s own address: no proxy is trusted'
      : `from ${settings.client_address_header} when a trusted proxy sends it`})` },
  { label: 'Trusted proxies', setting: 'auth.trusted_proxies', value: list(settings.trusted_proxies, 'none') },
  { label: 'Client networks', setting: 'auth.client_networks', value: list(settings.client_networks, 'any address') },
  { label: 'Session', setting: 'auth.session_idle_minutes, auth.session_absolute_hours',
    value: `ends after ${minutes(settings.session_idle_seconds)} idle, `
      + `${minutes(settings.session_absolute_seconds)} at most` },
  { label: 'Failed sign-ins', setting: 'auth.login_failure_limit, auth.login_lock_minutes',
    value: `${settings.login_failure_limit} in a row lock the account for ${minutes(settings.login_lock_seconds)}` },
  { label: 'Password sign-in', setting: 'auth.password_login',
    value: settings.password_login === 'everyone' ? 'for everyone' : 'for break-glass accounts only' },
  { label: 'Identity provider', setting: 'auth.oidc_issuer',
    value: settings.sso === null ? 'none' : `${settings.sso.label} (${settings.sso.issuer})` },
  ...(settings.sso === null ? [] : [{ label: 'Clock leeway', setting: 'auth.oidc_leeway_seconds',
    value: `${settings.sso.leeway_seconds} s` }]),
  { label: 'E-mail', setting: 'mail.host',
    value: settings.mail_configured ? 'sent' : 'off — password links are shown to the administrator' },
  { label: 'MCP sign-in for apps', setting: 'auth.mcp_oauth', value: settings.mcp_oauth ? 'on' : 'off' },
  { label: 'Token lifetime', setting: 'auth.token_default_days, auth.token_max_days',
    value: `${settings.token_default_days} days by default, ${settings.token_max_days} at most` },
]
