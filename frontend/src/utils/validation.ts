import type { Finding, Severity, ValidationIssue } from '@/types'

export const severityWeight: Record<Severity, number> = { INFO: 0, WARNING: 1, HIGH_RISK: 2, ERROR: 3 }

export function hasBlockingErrors(findings: Finding[]): boolean {
  return findings.some((item) => item.severity === 'ERROR' || item.block_submission)
}

export function requiresReason(findings: Finding[]): boolean {
  return findings.some((item) => item.severity === 'HIGH_RISK' && item.require_reason)
}

export function filterIssues(issues: ValidationIssue[], severity: Severity | ''): ValidationIssue[] {
  return severity ? issues.filter((item) => item.severity === severity) : issues
}

export function nextEntryIndex(current: number, total: number): number {
  return Math.min(current + 1, Math.max(0, total - 1))
}

