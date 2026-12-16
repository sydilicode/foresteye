import { mount } from '@vue/test-utils'
import InlineFinding from './InlineFinding.vue'
import SeverityBadge from './SeverityBadge.vue'
import { filterIssues, hasBlockingErrors, nextEntryIndex, requiresReason } from '@/utils/validation'
import type { Finding, Severity, ValidationIssue } from '@/types'

const finding = (severity: Severity, overrides: Partial<Finding> = {}): Finding => ({
  passed: false,
  severity,
  rule_code: `${severity}_RULE`,
  field_name: 'diameter_at_breast_height',
  message: '具体错误说明',
  block_submission: severity === 'ERROR',
  require_reason: severity === 'HIGH_RISK',
  ...overrides,
})

describe('异常等级展示', () => {
  it.each(['INFO', 'WARNING', 'HIGH_RISK', 'ERROR'] as Severity[])('renders %s badge', (severity) => {
    const wrapper = mount(SeverityBadge, { props: { severity } })
    expect(wrapper.classes()).toContain(severity.toLowerCase().replace('_', '-'))
  })

  it('shows inline message and emits suggested value only after click', async () => {
    const wrapper = mount(InlineFinding, {
      props: { finding: finding('HIGH_RISK', { suggested_value: '18.6', suggestion: '建议改为 18.6 cm' }) },
      global: { stubs: { ElButton: { template: '<button @click="$emit(\'click\')"><slot /></button>' } } },
    })
    expect(wrapper.text()).toContain('具体错误说明')
    expect(wrapper.text()).toContain('18.6')
    expect(wrapper.emitted('apply')).toBeUndefined()
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('apply')?.[0]).toEqual(['18.6'])
  })
})

describe('录入与工作台行为', () => {
  it('blocks submit only for blocking errors', () => {
    expect(hasBlockingErrors([finding('WARNING')])).toBe(false)
    expect(hasBlockingErrors([finding('ERROR')])).toBe(true)
  })

  it('requires a reason for retained high-risk values', () => {
    expect(requiresReason([finding('HIGH_RISK')])).toBe(true)
    expect(requiresReason([finding('WARNING')])).toBe(false)
  })

  it('moves keyboard focus index without overflowing', () => {
    expect(nextEntryIndex(2, 8)).toBe(3)
    expect(nextEntryIndex(7, 8)).toBe(7)
  })

  it('filters batch issues by severity', () => {
    const issues = [
      { id: '1', severity: 'ERROR' },
      { id: '2', severity: 'WARNING' },
    ] as ValidationIssue[]
    expect(filterIssues(issues, 'ERROR')).toHaveLength(1)
    expect(filterIssues(issues, '')).toHaveLength(2)
  })
})
