import type { AzureCollectionFilterValue } from '@/lib/azureCollectionFilter'
import { appendAzureOrganizations, appendProjectOrganization } from '@/lib/azureCollectionFilter'

const BASE = '/api'

function withProjectOrganization(
  query: URLSearchParams,
  organization?: AzureCollectionFilterValue,
) {
  appendProjectOrganization(query, organization ?? 'all')
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...init?.headers,
    },
  })
  if (response.status === 204) {
    return undefined as T
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const message =
      data?.detail?.message ||
      (typeof data?.detail === 'string' ? data.detail : null) ||
      'Não foi possível concluir a operação.'
    const error = new Error(message) as Error & {
      details?: string[]
      status: number
      detail?: { message?: string; duplicates?: TimeEntryDuplicate[] }
    }
    error.details = data?.detail?.details
    error.detail = typeof data?.detail === 'object' ? data.detail : undefined
    error.status = response.status
    throw error
  }
  return data as T
}

async function requestBlob(path: string, init?: RequestInit): Promise<Blob> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...init?.headers,
    },
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const message =
      data?.detail?.message ||
      (typeof data?.detail === 'string' ? data.detail : null) ||
      'Não foi possível concluir a operação.'
    throw new Error(message)
  }
  return response.blob()
}

export type CollaboratorAzureSource = {
  id?: number
  connection_id: number
  organization?: string
  team_project: string
  azure_unique_name?: string | null
}

export type Collaborator = {
  id: number
  name: string
  azure_name: string
  start_date: string
  end_date: string | null
  daily_hours: number | string
  active: boolean
  azure_sources?: CollaboratorAzureSource[]
}

export type CalendarException = {
  id: number
  date: string
  type: 'holiday' | 'optional_day' | 'work_release'
  description: string
}

export type WorkReleasePayload = {
  scope: 'team' | 'collaborators'
  collaborator_ids: number[]
  start_date: string
  end_date: string
  description: string
}

export type WorkReleaseResult = {
  scope: string
  start_date: string
  end_date: string
  description: string
  calendar_days: number
  collaborator_count: number
}

export type ImportWarning = {
  kind: string
  message: string
  row: number | null
}

export type ImportResult = {
  id: number
  filename: string
  imported_at: string
  row_count: number
  mapped_count: number
  unmapped_count: number
  warning_count: number
  status: string
  reference_year: number | null
  reference_month: number | null
  source: 'csv' | 'azure_api'
  warnings: ImportWarning[]
  sync_metadata?: Record<string, unknown> | null
}

export type AzureDevOpsStatus = {
  configured: boolean
  last_sync_at: string | null
}

export type AzureDevOpsTestResult = {
  ok: boolean
  message?: string | null
}

export type AzureDevOpsSyncIgnored = {
  task_id: string | null
  title: string | null
  reason: string
}

export type AzureDevOpsSyncPreviewAssignee = {
  assignee_name: string
  task_count: number
  mapped_collaborator_id: number | null
  mapped_collaborator_name: string | null
  ignored_by_rule: boolean
}

export type AzureDevOpsSyncCollection = {
  organization: string
  connection_id: number
  ok: boolean
  tasks_found: number
  mappable_tasks: number
  errors: string[]
  import_mode?: string | null
  wiql_queries_count?: number | null
  assignee_count?: number
  projects?: string[]
  work_date_field?: string | null
  work_date_field_label?: string | null
}

export type ConnectionImportCollaborator = {
  collaborator_id: number
  name: string
  team_project: string
  azure_unique_name: string | null
  azure_wiql_assignee: string | null
}

export type AzureDevOpsConnection = {
  id: number
  base_url: string
  organization: string
  project: string | null
  projects: string[]
  sync_enabled: boolean
  is_primary: boolean
  configured: boolean
  pat_configured: boolean
  pat_expires_at: string | null
  last_test_at: string | null
  last_test_ok: boolean | null
  import_collaborator_mode: 'all_project' | 'selected' | string
  import_collaborators: ConnectionImportCollaborator[]
}

export type AzureDevOpsSyncPreview = {
  period_label: string
  year: number
  month: number
  tasks_found: number
  mappable_tasks: number
  mapper_ignored_count: number
  assignees: AzureDevOpsSyncPreviewAssignee[]
  saved_ignored_assignees: string[]
  collections: AzureDevOpsSyncCollection[]
}

export type AzureDevOpsSyncResult = {
  period_label: string
  tasks_found: number
  created: number
  updated: number
  ignored: number
  ignored_items: AzureDevOpsSyncIgnored[]
  last_sync_at: string
  import_id: number
  collections: AzureDevOpsSyncCollection[]
}

export type AzureDevOpsSettings = {
  configured: boolean
  base_url: string | null
  organization: string | null
  project: string | null
  projects: string[]
  pat_configured: boolean
  pat_expires_at: string | null
  last_test_at: string | null
  last_test_ok: boolean | null
}

export type ProjectTrackingScopeOption = {
  key: string
  label: string
  team_project: string
  area_path: string
}

export type ProjectTrackingScopeSettings = {
  scopes: ProjectTrackingScopeOption[]
  ignored_scope_keys: string[]
}

export type AiSettings = {
  provider: string
  provider_label: string
  status: 'not_configured' | 'configured' | 'error'
  api_key_configured: boolean
  model_id: string | null
  enabled: boolean
  last_test_at: string | null
  last_test_ok: boolean | null
  last_test_message: string | null
}

export type InconsistenciesReportSettings = {
  copy_intro_requires_review: string
  copy_intro_ok: string
  updated_at: string | null
}

export type AiModel = {
  id: string
  display_name: string | null
}

export type AiTestResult = {
  ok: boolean
  message: string
}

export type ImportPreview = {
  filename: string
  row_count: number
  year: number
  month: number
  min_date: string
  max_date: string
  primary_count: number
  outside_primary_count: number
  periods: Array<{ year: number; month: number; count: number }>
}

export type DayTask = {
  task_id: string
  title: string
  completed_hours: number | string | null
  state: string | null
  project: string | null
  activity_category: string | null
  azure_organization?: string | null
  azure_team_project?: string | null
  azure_url?: string | null
}

export type DayLaunchVerification = {
  kind: string
  message: string
  tasks?: Array<{
    task_id: string
    title: string
    state_label: string
    completed_hours?: number | string | null
    estimated_hours?: number | string | null
    effective_hours?: number | string | null
    project?: string | null
    azure_url?: string | null
  }>
}

export type DayResult = {
  date: string
  expected: number | string
  executed: number | string
  difference: number | string
  status: string
  hours_source: string
  task_count: number
  tasks: DayTask[]
  absence_type?: string | null
  absence_note?: string | null
  absence_excused_hours?: number | string | null
  launch_verification?: DayLaunchVerification | null
}

export type CollaboratorAbsence = {
  id: number
  collaborator_id: number
  type: 'medical_certificate' | 'vacation' | 'day_off' | 'leave' | 'work_release' | 'other'
  start_date: string
  end_date: string
  note: string | null
  excused_hours?: number | string | null
}

export type CollaboratorSummary = {
  collaborator: Collaborator
  expected: number | string
  executed: number | string
  adherence: number | string
  regular: number
  incomplete: number
  missing: number
  excess: number
  not_required: number
  justified_absence: number
}

export type DashboardRow = CollaboratorSummary & {
  days: DayResult[]
}

export type Dashboard = {
  year: number
  month: number
  indicators: {
    collaborators: number
    expected_hours: number | string
    executed_hours: number | string
    adherence: number | string
    regular: number
    incomplete: number
    missing: number
    excess: number
  }
  rows: DashboardRow[]
  daily_adherence: Array<{
    date: string
    adherence: number | string
    collaborators: number
  }>
}

export type PeriodObservations = {
  year: number
  month: number
  period_label: string
  text: string
}

export type CollaboratorAnalysis = {
  summary: CollaboratorSummary
  days: DayResult[]
}

export type ReportOpenTask = {
  task_id: string
  title: string
  work_date: string
  state: string | null
  state_label: string
  completed_hours: number | string | null
  activity_category?: string | null
  project?: string | null
  azure_url?: string | null
}

export type InconsistenciesReportRow = {
  collaborator: Collaborator
  situation: 'ok' | 'pending'
  adherence: number | string
  missing: number
  incomplete: number
  excess: number
  summary_text: string
  pending_days: DayResult[]
  open_tasks: ReportOpenTask[]
}

export type MonthScheduleCalendarItem = {
  id: number
  date: string
  type: 'holiday' | 'optional_day' | 'work_release'
  description: string
}

export type MonthScheduleAbsenceItem = {
  id: number
  collaborator_id: number
  collaborator_name: string
  type: string
  start_date: string
  end_date: string
  note: string | null
}

export type MonthScheduleContext = {
  calendar_exceptions: MonthScheduleCalendarItem[]
  absences: MonthScheduleAbsenceItem[]
  summary: {
    calendar_exceptions: number
    calendar_work_release: number
    absences_total: number
    medical_certificate: number
    vacation: number
    work_release: number
    day_off: number
    leave: number
    other: number
  }
}

export type InconsistenciesReport = {
  year: number
  month: number
  indicators: {
    collaborators: number
    ok: number
    with_issues: number
    missing: number
    incomplete: number
    excess: number
    open_tasks: number
  }
  rows: InconsistenciesReportRow[]
  month_schedule: MonthScheduleContext
}

export type ProjectScope = {
  key: string
  label: string
  team_project: string
  area_path: string | null
  organization?: string | null
}

export type ProjectOverview = {
  year: number
  month: number
  scope_key: string | null
  indicators: {
    projects_tracked: number
    sprints_in_period: number
    stories_created: number
    stories_completed: number
    stories_in_progress: number
    stories_pending: number
    stories_added_after_start: number
    impediments_identified: number
  }
  project_cards: Array<{
    scope_key: string
    label: string
    team_project: string
    area_path: string | null
    sprints: number
    stories_created: number
    stories_completed: number
    stories_in_progress: number
    stories_pending: number
  }>
  limitations: string[]
  data_source: string
}

export type ProjectSprintRow = {
  sprint_key: string
  team_project: string
  name: string
  path: string
  start_date: string
  finish_date: string
  status: string
  stories_total: number
  stories_created_in_sprint: number
  stories_completed_in_sprint: number
  stories_pending: number
  completion_percent: number | null
  completion_denominator: number
  completion_numerator: number
}

export type ProjectSprints = {
  year: number
  month: number
  scope_key: string | null
  rows: ProjectSprintRow[]
  limitations: string[]
}

export type ProjectEvolutionStoryRef = {
  work_item_id: number
  title: string
  azure_url: string
  state_at_cut?: string | null
  impediment?: string | null
}

export type ProjectEvolutionEntry = {
  sprint_key: string
  team_project: string
  name: string
  path: string
  start_date: string
  finish_date: string
  status: string
  metrics: {
    stories_total: number
    stories_completed_in_sprint: number
    stories_pending: number
    stories_in_progress: number
    completion_percent: number | null
  }
  completed_stories: ProjectEvolutionStoryRef[]
  pending_stories: ProjectEvolutionStoryRef[]
  impediments: ProjectEvolutionStoryRef[]
}

export type SprintRef = {
  sprint_key: string
  name: string
  start_date: string
  finish_date: string
  status: string
}

export type ProjectReportType = 'monthly' | 'sprints' | 'evolution' | 'consolidated'

export type ProjectReport = {
  report_type: ProjectReportType
  title: string
  year: number
  month: number | null
  scope_key: string | null
  scope_label: string
  generated_at: string
  sections: Array<{ heading: string; body: string | null; bullets: string[] }>
  full_text: string
  limitations: string[]
  data_source: string
}

export type ProjectEvolution = {
  year: number
  month: number | null
  scope_key: string
  scope_label: string
  team_project: string
  area_path: string | null
  timeline: ProjectEvolutionEntry[]
  limitations: string[]
  data_source: string
}

export type SprintAnalysisEvidenceItem = {
  kind: 'fact' | 'inference' | 'recommendation'
  text: string
  evidence_ids: number[]
}

export type SprintAnalysisDeliveryStage =
  | 'planned'
  | 'started'
  | 'in_progress'
  | 'completed'
  | 'validated'

export type SprintAnalysisResultV2 = {
  schema_version?: number
  executive_summary: string
  work_fronts?: Array<{
    name: string
    summary: string
    expected_benefit: string
    situation: string
    story_ids: number[]
  }>
  deliveries?: Array<{
    title: string
    stage: SprintAnalysisDeliveryStage
    narrative: string
    relevance: string
    story_ids: number[]
  }>
  team_highlights?: Array<{
    name: string
    primary_front: string
    activity_summary: string
    story_ids: number[]
    task_ids: number[]
  }>
  risks?: {
    confirmed_impediments: Array<{
      description: string
      impact: string
      known_status: string
      recommended_action?: string | null
      evidence_ids: number[]
      kind: SprintAnalysisEvidenceItem['kind']
    }>
    registered_challenges: Array<{
      description: string
      impact: string
      known_status: string
      recommended_action?: string | null
      evidence_ids: number[]
      kind: SprintAnalysisEvidenceItem['kind']
    }>
    alerts: Array<{
      description: string
      impact: string
      known_status: string
      recommended_action?: string | null
      evidence_ids: number[]
      kind: SprintAnalysisEvidenceItem['kind']
    }>
  }
  management_actions?: Array<{
    action: string
    reason: string
    priority: 'alta' | 'media' | 'baixa'
    responsible?: string | null
    evidence_ids: number[]
  }>
  comparison_narrative?: string | null
  timeline?: SprintAnalysisEvidenceItem[]
  changes_between_sprints?: SprintAnalysisEvidenceItem[]
  impediments_note?: string | null
  advances?: SprintAnalysisEvidenceItem[]
  challenges?: SprintAnalysisEvidenceItem[]
  impediments?: SprintAnalysisEvidenceItem[]
  attention_points?: SprintAnalysisEvidenceItem[]
  next_steps?: SprintAnalysisEvidenceItem[]
}

export type SprintAnalysis = {
  id: number
  status: 'pending' | 'running' | 'success' | 'error' | string
  scope_key: string
  scope_label: string
  team_project: string
  area_path: string | null
  year: number
  month: number
  sprint_keys: string[]
  model: string | null
  stories_count: number | null
  tasks_count: number | null
  generated_at: string | null
  error_message: string | null
  pack: {
    analysis_at?: string
    scope_label?: string
    criteria?: Record<string, string>
    multiple_sprints?: boolean
    impediments_note?: string | null
    limitations?: string[]
    consolidated?: Record<string, number | null>
    sprints?: Array<{
      sprint_key: string
      name: string
      team_project: string
      area_label?: string
      path: string
      start_date: string
      finish_date: string
      status: string
      indicators: Record<string, number | null>
      stories: Array<{
        work_item_id: number
        title: string
        azure_url: string
        state_at_cut?: string | null
        assignee_at_cut?: string | null
        feature?: { title?: string; work_item_type?: string } | null
        bucket?: string
        movements?: string[]
      }>
    }>
    collaborators?: Array<{
      name: string
      stories: number
      tasks: number
      completed: number
      in_progress: number
      pending: number
      items: Array<{
        kind: string
        work_item_id: number
        title: string
        azure_url: string
        bucket: string
        sprint_name?: string
      }>
      reassignments?: Array<{ work_item_id: number; from?: string | null; to?: string | null }>
    }>
    evidence_index?: Array<{ work_item_id: number; title: string; azure_url: string; kind: string }>
    explicit_impediments?: Array<{
      work_item_id: number
      title: string
      azure_url: string
      description: string
      assignee?: string | null
      story_assignee?: string | null
      sprint_name?: string | null
      sprint_names?: string[]
      impediment_field?: string | null
      resolution_status?: 'active' | 'resolved' | 'unknown' | string
      resolution_summary?: string | null
      detail_missing?: boolean
      detail_note?: string | null
      evidences?: Array<{
        work_item_id: number
        work_item_kind: 'story' | 'task' | string
        work_item_title?: string | null
        azure_url?: string | null
        author?: string | null
        created_at?: string | null
        text: string
      }>
    }>
  } | null
  result: SprintAnalysisResultV2 | null
  evidence: Array<{ work_item_id: number; title: string; azure_url: string; kind: string }> | null
}

export type ExecutiveReport = Omit<SprintAnalysis, 'scope_key'> & {
  report_type: ProjectReportType
  scope_key: string | null
  scope_keys: string[]
}

export type ProjectSprintDetail = {
  sprint_key: string
  team_project: string
  name: string
  path: string
  start_date: string
  finish_date: string
  status: string
  metrics: {
    stories_total: number
    stories_created_in_sprint: number
    stories_completed_in_sprint: number
    stories_in_progress: number
    stories_pending: number
    stories_added_after_start: number
    stories_removed: number
    completion_percent: number | null
    completion_denominator: number
    completion_numerator: number
  }
  limitations: string[]
  stories: Array<{
    work_item_id: number
    title: string
    state_at_start: string | null
    state_at_cut: string | null
    state_current: string | null
    created_at: string | null
    completed_at: string | null
    area_path: string | null
    iteration_current: string | null
    assignee: string | null
    impediment: string | null
    created_in_sprint: boolean
    completed_in_sprint: boolean
    added_after_start: boolean
    azure_url: string
  }>
}

export type TimeEntryDuplicate = {
  task_id: number | null
  title: string
  reference_date: string
  estimated_hours: number | string | null
  origin: string
}

export type TimeEntryStory = {
  id: number
  title: string
  state: string | null
  project: string
  area_path: string | null
  iteration_path: string | null
  url: string | null
  accessible: boolean
  blocked_reason: string | null
}

export type TimeEntryContext = {
  azure_configured: boolean
  azure_error: string | null
  projects: string[]
  assignee_name: string | null
  suggested_hours: number | string
  today: string
  story: TimeEntryStory | null
  defaults: {
    task_type: string
    activity: string
    executed_hours: string
    impediment: string
    impediment_hours: string
    state: string
    assignee: string | null
  }
  adherence_note: string
}

export type TimeEntryDraft = {
  reference_date: string
  title: string
  description: string
  estimated_hours: number
  operation_key: string
  confirm?: boolean
  acknowledge_duplicate?: boolean
  justification?: string | null
}

export type TimeEntryPreview = {
  story_id: number
  story_title: string
  title: string
  description: string
  reference_date: string
  estimated_hours: number | string
  task_type: string
  activity: string
  assignee: string
  state: string
  duplicates: TimeEntryDuplicate[]
}

export type TimeEntryRegistered = {
  operation_key: string
  task_id: number | null
  title: string
  reference_date: string
  url: string | null
  already_registered: boolean
  message: string
}

export type TimeEntryDayTask = {
  task_id: number | null
  title: string
  estimated_hours: number | string | null
  executed_hours: number | string | null
  state: string | null
  url: string | null
  origin: 'module' | 'azure'
  operation_status: string | null
}

export type TimeEntryDay = {
  date: string
  azure_checked: boolean
  azure_error: string | null
  tasks: TimeEntryDayTask[]
}

export type TimeEntryLast = {
  title: string
  description: string
  estimated_hours: number | string
  reference_date: string
}

export type TimeEntryCalendarDay = {
  date: string
  weekend: boolean
  exception_label: string | null
  exception_type: string | null
  absence_label: string | null
  suggested: boolean
  launch_state: 'complete' | 'pending' | 'dispensed' | null
  status_label: string | null
}

export type TimeEntryCalendar = {
  year: number
  month: number
  suggested_hours: number | string
  days: TimeEntryCalendarDay[]
}

export type TimeEntryBatchItem = {
  operation_key: string
  reference_date: string
  title: string
  description?: string | null
  estimated_hours: number | string | null
  status: string
  message: string
  task_id: number | null
  url: string | null
  duplicates: TimeEntryDuplicate[]
}

export type TimeEntryBatchResult = {
  total: number
  created: number
  pending: number
  failed: number
  items: TimeEntryBatchItem[]
}

export type ConferenceTask = {
  task_id: string
  title: string
  state: string | null
  estimated_hours: number | string
  executed_hours: number | string
  url: string | null
  project: string | null
}

export type ConferenceDay = {
  date: string
  estimated_hours: number | string
  executed_hours: number | string
  recognized_hours: number | string
  missing_hours: number | string
  expected_hours: number | string
  status: string
  status_label: string
  hours_source: string
  hours_source_label: string
  suggested_hours: number | string
  pending: boolean
  tasks: ConferenceTask[]
}

export type ConferenceReport = {
  year: number
  month: number
  checked_at: string
  assignee_name: string
  daily_hours: number | string
  collaborator_matched: boolean
  adherence: number | string
  expected_hours: number | string
  recognized_hours: number | string
  estimated_hours: number | string
  executed_hours: number | string
  obligatory_days: number
  complete_days: number
  incomplete_days: number
  missing_days: number
  excess_days: number
  dispensed_days: number
  missing_hours: number | string
  pending: ConferenceDay[]
  days: ConferenceDay[]
  empty_message: string | null
  executed_limit_note: string
}

export type TimeEntrySuggestion = {
  title: string
  description: string
  activities: string | null
  result: string | null
  hours: number | string | null
}

export type TimeEntryOperation = {
  operation_key: string
  reference_date: string
  title: string
  description: string | null
  estimated_hours: number | string
  assignee_name: string
  story_id: number
  story_title: string | null
  task_id: number | null
  task_state: string | null
  status: string
  url: string | null
  error_message: string | null
  justification: string | null
  submitted_at: string | null
}

export type IssueAuditSummary = {
  id: number
  created_at: string
  finished_at: string | null
  requester: string | null
  organization: string
  project: string
  work_item_type: string
  period_criterion: 'created' | 'changed'
  year: number
  comment_scope: 'all' | 'period'
  person_name: string
  person_identity_id: string | null
  person_unique_name: string | null
  profile_id?: string | null
  state_filter?: string | null
  period_start?: string | null
  period_end?: string | null
  status: 'queued' | 'running' | 'complete' | 'partial' | 'failed' | 'cancelled' | 'ambiguous'
  issues_found: number
  issues_processed: number
  comments_analyzed: number
  comments_matched: number
  failure_count: number
  progress_percent: number
  error_message: string | null
  limitations: string[]
}

export type IssueAuditComment = {
  id: string
  author: string
  author_id: string | null
  author_unique_name: string | null
  created_at: string | null
  created_at_local: string | null
  text: string
  is_deleted: boolean | null
}

export type IssueAuditIssue = {
  id: number
  title: string
  state: string
  assigned_to: string
  url: string
  comment_count: number | null
  person_comment_count: number
  person_commented: boolean
  error: string | null
  comments: IssueAuditComment[]
  all_comments?: IssueAuditComment[]
}

export type IssueAuditCandidate = {
  id: string | null
  display_name: string | null
  unique_name: string | null
  descriptor: string | null
}

export type IssueAuditDetail = IssueAuditSummary & {
  failed_ids: number[]
  result: {
    issues: IssueAuditIssue[]
    candidates: IssueAuditCandidate[]
    issues_with_person: number
    issues_without_person: number
    ambiguous: boolean
  } | null
}

export type IssueAuditPeople = {
  status: 'matched' | 'ambiguous' | 'not_found' | 'unavailable'
  people: IssueAuditCandidate[]
  message: string | null
}

export type IssueAuditValidationRecord = {
  id: number
  query_id: number
  created_at: string
  updated_at: string | null
  payload: {
    validated_at: string
    methodology: { limitation: string; risks: string[] }
    coverage: {
      consistent: boolean
      wiql_count: number
      stored_count: number
      missing_count: number
      extra_count: number
      duplicate_stored_ids: number[]
      wiql_limitation_notes: string[]
    }
    metrics: {
      coverage_consistent: boolean
      sample_size: number
      sample_auto_confere: number
      sample_auto_divergencia: number
      sample_auto_nao_verificado: number
      sample_divergence_rate: number | null
      manual_confere: number
      manual_divergencia: number
      manual_nao_verificado: number
      manual_divergence_rate: number | null
      disclaimer: string
    }
    sample: {
      issue_ids: number[]
      items: Array<{
        issue_id: number
        url: string | null
        title: string
        auto_status: string
        divergence: string | null
        original: { comment_count: number | null; person_comment_count: number | null }
        reextracted: { comment_count: number; person_comment_count: number } | null
        comments_preview: Array<{
          author: string
          author_id: string | null
          created_at_local: string | null
          text_preview: string
          matched_person: boolean
        }>
      }>
    }
    manual_reviews: Array<{
      issue_id: number
      status: 'confere' | 'divergencia' | 'nao_verificado'
      real_comment_count: number | null
      real_person_comment_count: number | null
      divergence_type: string | null
      notes: string | null
      reviewed_by: string | null
      reviewed_at: string
    }>
  }
}

export type ImpedimentSituation = 'all' | 'open' | 'pending' | 'tracking' | 'resolved' | 'discarded'

export type ImpedimentSyncSummary = {
  projects_consulted?: string[]
  failures?: Array<{ label: string; message: string }>
  projects_failed?: Array<{ label: string; message: string }>
  new_impediments?: number
  updated_impediments?: number
  recurrences?: number
  sprints_analyzed?: number
  work_items_analyzed?: number
  comments_analyzed?: number
  notes?: string[]
  complete?: boolean
}

export type ImpedimentSync = {
  id: number
  status: string
  created_at: string | null
  finished_at: string | null
  organization: string
  year: number
  month: number
  progress?: { current_label?: string; completed?: number; total?: number; organization?: string } | null
  summary?: ImpedimentSyncSummary | null
  error_message?: string | null
}

export type ImpedimentItem = {
  id: number
  organization: string
  team_project: string
  initiative_label: string
  scope_key: string
  management_status: 'pending' | 'tracking' | 'resolved' | 'discarded'
  azure_status: string
  work_item_id: number
  work_item_type: string | null
  work_item_title: string | null
  parent_work_item_id: number | null
  parent_title: string | null
  sprint_name: string | null
  current_sprint_name: string | null
  comment_text: string
  comment_author: string | null
  comment_created_at: string | null
  resolved_at: string | null
  resolved_by: string | null
  azure_url: string | null
  source_kind: string
  recurrence_suspected: boolean
  days_open: number | null
  latest_observation: string | null
  latest_observation_by: string | null
  latest_observation_at: string | null
  azure_replied: boolean
  azure_reply_at: string | null
  azure_reply_by: string | null
}

export type ImpedimentReportSprint = {
  sprint_key: string
  organization: string
  scope_key: string
  initiative_label: string
  team_project: string
  name: string
  start_date: string
  finish_date: string
  status: string
  impediment_count: number
}

export type ImpedimentReportPreview = {
  sprint_count: number
  impediment_count: number
  ready: boolean
}

export type ImpedimentDashboard = {
  year: number
  month: number
  prior: boolean
  situation: ImpedimentSituation
  indicators: {
    total: number
    pending: number
    tracking: number
    resolved: number
    impacted_projects: number
  }
  by_project: Array<{
    label: string
    scope_key: string
    pending: number
    tracking: number
    resolved: number
    total: number
  }>
  follow_up: {
    avg_resolution_days: number | null
    oldest_open_days: number | null
    sprints_analyzed: number | null
    work_items_with_impediment: number
  }
  options: {
    projects: Array<{ scope_key: string; label: string }>
    sprints: string[]
  }
  total_found: number
  items: ImpedimentItem[]
  sync: ImpedimentSync | null
}

export const api = {
  health: () => request<{ status: string }>('/health'),
  listCollaborators: () => request<Collaborator[]>('/collaborators'),
  createCollaborator: (payload: Omit<Collaborator, 'id'>) =>
    request<Collaborator>('/collaborators', { method: 'POST', body: JSON.stringify(payload) }),
  updateCollaborator: (id: number, payload: Partial<Omit<Collaborator, 'id'>>) =>
    request<Collaborator>(`/collaborators/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  registerDismissal: (id: number, end_date: string) =>
    request<Collaborator>(`/collaborators/${id}/dismissal`, {
      method: 'POST',
      body: JSON.stringify({ end_date }),
    }),
  deleteCollaborator: (id: number) => request<void>(`/collaborators/${id}`, { method: 'DELETE' }),
  listExceptions: () => request<CalendarException[]>('/calendar-exceptions'),
  createException: (payload: Omit<CalendarException, 'id'>) =>
    request<CalendarException>('/calendar-exceptions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateException: (id: number, payload: Omit<CalendarException, 'id'>) =>
    request<CalendarException>(`/calendar-exceptions/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteException: (id: number) => request<void>(`/calendar-exceptions/${id}`, { method: 'DELETE' }),
  createWorkRelease: (payload: WorkReleasePayload) =>
    request<WorkReleaseResult>('/work-releases', { method: 'POST', body: JSON.stringify(payload) }),
  deleteImport: (id: number) => request<void>(`/imports/${id}`, { method: 'DELETE' }),
  listImports: () => request<ImportResult[]>('/imports'),
  latestImport: () => request<ImportResult | null>('/imports/latest'),
  previewImport: async (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return request<ImportPreview>('/imports/preview', { method: 'POST', body })
  },
  uploadImport: async (file: File, year: number, month: number) => {
    const body = new FormData()
    body.append('file', file)
    body.append('year', String(year))
    body.append('month', String(month))
    return request<ImportResult>('/imports', { method: 'POST', body })
  },
  getAzureDevOpsStatus: () => request<AzureDevOpsStatus>('/azure-devops/status'),
  testAzureDevOpsConnection: () =>
    request<AzureDevOpsTestResult>('/azure-devops/test-connection', { method: 'POST' }),
  previewAzureDevOpsSync: (
    year: number,
    month: number,
    connectionIds: number[] = [],
  ) =>
    request<AzureDevOpsSyncPreview>('/azure-devops/sync-preview', {
      method: 'POST',
      body: JSON.stringify({ year, month, connection_ids: connectionIds }),
    }),
  syncAzureDevOps: (
    year: number,
    month: number,
    ignoreAssigneeNames: string[] = [],
    connectionIds: number[] = [],
  ) =>
    request<AzureDevOpsSyncResult>('/azure-devops/sync', {
      method: 'POST',
      body: JSON.stringify({
        year,
        month,
        ignore_assignee_names: ignoreAssigneeNames,
        connection_ids: connectionIds,
      }),
    }),
  getAzureDevOpsSettings: () => request<AzureDevOpsSettings>('/settings/azure-devops'),
  listAzureDevOpsConnections: () => request<AzureDevOpsConnection[]>('/settings/azure-devops/connections'),
  createAzureDevOpsConnection: (payload: {
    base_url: string
    organization: string
    projects: string[]
    sync_enabled?: boolean
    is_primary?: boolean
    import_collaborator_mode?: string
  }) =>
    request<AzureDevOpsConnection>('/settings/azure-devops/connections', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateAzureDevOpsConnection: (
    id: number,
    payload: {
      base_url?: string
      organization?: string
      projects?: string[]
      sync_enabled?: boolean
      is_primary?: boolean
      import_collaborator_mode?: string
    },
  ) =>
    request<AzureDevOpsConnection>(`/settings/azure-devops/connections/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  putAzureDevOpsImportCollaborators: (
    id: number,
    payload: {
      import_collaborator_mode: string
      collaborators: {
        collaborator_id: number
        team_project: string
        azure_unique_name?: string | null
        azure_wiql_assignee?: string | null
      }[]
    },
  ) =>
    request<AzureDevOpsConnection>(`/settings/azure-devops/connections/${id}/import-collaborators`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  validateAzureDevOpsAssignee: (
    connectionId: number,
    payload: { collaborator_id: number; team_project: string },
  ) =>
    request<{ display_name: string; unique_name: string; wiql_literal: string }>(
      `/settings/azure-devops/connections/${connectionId}/validate-assignee`,
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  deleteAzureDevOpsConnection: (id: number) =>
    request<void>(`/settings/azure-devops/connections/${id}`, { method: 'DELETE' }),
  testAzureDevOpsConnectionById: (id: number) =>
    request<AzureDevOpsTestResult>(`/settings/azure-devops/connections/${id}/test`, { method: 'POST' }),
  updateAzureDevOpsCredentials: (payload: { pat: string | null; pat_expires_at: string | null }) =>
    request<AzureDevOpsSettings>('/settings/azure-devops/credentials', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  listAzureDevOpsProjects: (params?: { organization?: string; connectionId?: number }) => {
    const query = new URLSearchParams()
    if (params?.organization) query.set('organization', params.organization)
    if (params?.connectionId != null) query.set('connection_id', String(params.connectionId))
    const suffix = query.toString() ? `?${query.toString()}` : ''
    return request<string[]>(`/azure-devops/projects${suffix}`)
  },
  updateAzureDevOpsSettings: (payload: {
    base_url: string
    organization: string
    projects: string[]
    pat: string | null
    pat_expires_at: string | null
  }) =>
    request<AzureDevOpsSettings>('/settings/azure-devops', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  testAzureDevOpsSettings: () =>
    request<AzureDevOpsTestResult>('/settings/azure-devops/test-connection', { method: 'POST' }),
  getProjectTrackingScopeSettings: () =>
    request<ProjectTrackingScopeSettings>('/settings/project-tracking/scopes'),
  updateProjectTrackingIgnoredScopes: (ignored_scope_keys: string[]) =>
    request<ProjectTrackingScopeSettings>('/settings/project-tracking/ignored-scopes', {
      method: 'PUT',
      body: JSON.stringify({ ignored_scope_keys }),
    }),
  getInconsistenciesReportSettings: () =>
    request<InconsistenciesReportSettings>('/settings/inconsistencies-report'),
  updateInconsistenciesReportSettings: (payload: {
    copy_intro_requires_review: string
    copy_intro_ok: string
  }) =>
    request<InconsistenciesReportSettings>('/settings/inconsistencies-report', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  getGeminiSettings: () => request<AiSettings>('/settings/gemini'),
  updateGeminiSettings: (payload: {
    api_key: string | null
    clear_api_key?: boolean
    model_id: string | null
    enabled: boolean | null
  }) =>
    request<AiSettings>('/settings/gemini', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteGeminiApiKey: () => request<AiSettings>('/settings/gemini/api-key', { method: 'DELETE' }),
  listGeminiModels: () =>
    request<{ models: AiModel[] }>('/settings/gemini/models').then((data) => data.models),
  testGeminiSettings: () => request<AiTestResult>('/settings/gemini/test-connection', { method: 'POST' }),
  dashboard: (params: {
    year: number
    month: number
    collaborator_id?: number
    status?: string
    azureOrganization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({ year: String(params.year), month: String(params.month) })
    if (params.collaborator_id) query.set('collaborator_id', String(params.collaborator_id))
    if (params.status) query.set('status', params.status)
    if (params.azureOrganization) appendAzureOrganizations(query, params.azureOrganization)
    return request<Dashboard>(`/dashboard?${query}`)
  },
  periodObservations: (params: { year: number; month: number; collaborator_id?: number }) => {
    const query = new URLSearchParams({ year: String(params.year), month: String(params.month) })
    if (params.collaborator_id) query.set('collaborator_id', String(params.collaborator_id))
    return request<PeriodObservations>(`/dashboard/period-observations?${query}`)
  },
  analysis: (
    id: number,
    year: number,
    month: number,
    azureOrganization?: AzureCollectionFilterValue,
  ) => {
    const query = new URLSearchParams({ year: String(year), month: String(month) })
    if (azureOrganization) appendAzureOrganizations(query, azureOrganization)
    return request<CollaboratorAnalysis>(`/collaborators/${id}/analysis?${query}`)
  },
  listAbsences: (collaboratorId: number) =>
    request<CollaboratorAbsence[]>(`/collaborators/${collaboratorId}/absences`),
  createAbsence: (
    collaboratorId: number,
    payload: Omit<CollaboratorAbsence, 'id' | 'collaborator_id'>,
  ) =>
    request<CollaboratorAbsence>(`/collaborators/${collaboratorId}/absences`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteAbsence: (collaboratorId: number, absenceId: number) =>
    request<void>(`/collaborators/${collaboratorId}/absences/${absenceId}`, { method: 'DELETE' }),
  inconsistenciesReport: (params: {
    year: number
    month: number
    situation?: 'ok' | 'pending'
    issue_type?: 'missing' | 'incomplete' | 'excess'
    collaboratorId?: number
    azureOrganization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({ year: String(params.year), month: String(params.month) })
    if (params.situation) query.set('situation', params.situation)
    if (params.issue_type) query.set('issue_type', params.issue_type)
    if (params.collaboratorId) query.set('collaborator_id', String(params.collaboratorId))
    if (params.azureOrganization) appendAzureOrganizations(query, params.azureOrganization)
    return request<InconsistenciesReport>(`/inconsistencies-report?${query}`)
  },
  listProjectScopes: (organization?: AzureCollectionFilterValue) => {
    const query = new URLSearchParams()
    withProjectOrganization(query, organization)
    return request<ProjectScope[]>(`/projects/scopes?${query}`)
  },
  projectOverview: (params: {
    year: number
    month: number
    scope_key?: string
    organization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({
      year: String(params.year),
      month: String(params.month),
    })
    if (params.scope_key) query.set('scope_key', params.scope_key)
    withProjectOrganization(query, params.organization)
    return request<ProjectOverview>(`/projects/overview?${query}`)
  },
  projectSprints: (params: {
    year: number
    month: number
    scope_key: string
    organization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({
      year: String(params.year),
      month: String(params.month),
      scope_key: params.scope_key,
    })
    withProjectOrganization(query, params.organization)
    return request<ProjectSprints>(`/projects/sprints?${query}`)
  },
  listSprintRefs: (params: {
    year: number
    month: number
    scope_key: string
    organization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({
      year: String(params.year),
      month: String(params.month),
      scope_key: params.scope_key,
    })
    withProjectOrganization(query, params.organization)
    return request<SprintRef[]>(`/projects/sprint-refs?${query}`)
  },
  projectReport: (params: {
    report_type: ProjectReportType
    year: number
    month: number
    scope_key?: string
    organization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({
      report_type: params.report_type,
      year: String(params.year),
      month: String(params.month),
    })
    if (params.scope_key) query.set('scope_key', params.scope_key)
    withProjectOrganization(query, params.organization)
    return request<ProjectReport>(`/projects/reports?${query}`)
  },
  projectEvolution: (params: {
    year: number
    month: number
    scope_key: string
    organization?: AzureCollectionFilterValue
  }) => {
    const query = new URLSearchParams({
      year: String(params.year),
      scope_key: params.scope_key,
      month: String(params.month),
    })
    withProjectOrganization(query, params.organization)
    return request<ProjectEvolution>(`/projects/evolution?${query}`)
  },
  impedimentDashboard: (params: {
    year: number
    month: number
    organization?: AzureCollectionFilterValue
    scope_key?: string
    sprint_name?: string
    situation: ImpedimentSituation
    q?: string
    prior?: boolean
  }) => {
    const query = new URLSearchParams({
      year: String(params.year),
      month: String(params.month),
      situation: params.situation,
    })
    if (params.organization && params.organization !== 'all') query.set('organization', params.organization)
    if (params.scope_key) query.set('scope_key', params.scope_key)
    if (params.sprint_name) query.set('sprint_name', params.sprint_name)
    if (params.q) query.set('q', params.q)
    if (params.prior) query.set('prior', 'true')
    return request<ImpedimentDashboard>(`/projects/impediments?${query}`)
  },
  syncImpediments: (payload: { year: number; month: number; organization?: AzureCollectionFilterValue }) =>
    request<ImpedimentSync>('/projects/impediments/sync', {
      method: 'POST',
      body: JSON.stringify({
        year: payload.year,
        month: payload.month,
        organization: payload.organization && payload.organization !== 'all' ? payload.organization : null,
      }),
    }),
  impedimentSync: (id: number) => request<ImpedimentSync>(`/projects/impediments/sync/${id}`),
  resolveImpediment: (id: number, note?: string) =>
    request<{ ok: boolean }>(`/projects/impediments/${id}/resolve`, {
      method: 'POST',
      body: JSON.stringify({ note: note || null }),
    }),
  trackImpediment: (id: number) =>
    request<{ ok: boolean }>(`/projects/impediments/${id}/tracking`, { method: 'POST' }),
  reopenImpediment: (id: number) =>
    request<{ ok: boolean }>(`/projects/impediments/${id}/reopen`, { method: 'POST' }),
  discardImpediment: (id: number, note?: string) =>
    request<{ ok: boolean }>(`/projects/impediments/${id}/discard`, {
      method: 'POST',
      body: JSON.stringify({ note: note ?? null }),
    }),
  replyImpedimentOnAzure: (id: number, text: string) =>
    request<{ ok: boolean; comment_id?: number | null }>(`/projects/impediments/${id}/reply`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  observeImpediment: (id: number, text: string) =>
    request<{ ok: boolean }>(`/projects/impediments/${id}/observations`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  impedimentHistory: (id: number) =>
    request<{ items: Array<{ id: number; created_at: string; kind: string; actor: string | null; message: string }> }>(
      `/projects/impediments/${id}/history`,
    ),
  impedimentReportSprints: (params: {
    year: number
    month: number
    organization?: AzureCollectionFilterValue
    scope_key?: string
  }) => {
    const query = new URLSearchParams({
      year: String(params.year),
      month: String(params.month),
    })
    if (params.organization && params.organization !== 'all') query.set('organization', params.organization)
    if (params.scope_key) query.set('scope_key', params.scope_key)
    return request<{ sprints: ImpedimentReportSprint[]; default_sprint_keys: string[] }>(
      `/projects/impediments/report/sprints?${query}`,
    )
  },
  impedimentReportPreview: (payload: {
    year: number
    month: number
    organization?: AzureCollectionFilterValue
    scope_key?: string
    sprint_keys: string[]
    situation: 'all' | 'open' | 'resolved'
    include_azure_comments: boolean
    include_management_notes: boolean
    include_prior_pending: boolean
    include_ai_analysis?: boolean
  }) =>
    request<ImpedimentReportPreview>('/projects/impediments/report/preview', {
      method: 'POST',
      body: JSON.stringify({
        ...payload,
        organization: payload.organization && payload.organization !== 'all' ? payload.organization : null,
        scope_key: payload.scope_key || null,
      }),
    }),
  exportImpedimentReport: (payload: {
    year: number
    month: number
    organization?: AzureCollectionFilterValue
    scope_key?: string
    sprint_keys: string[]
    situation: 'all' | 'open' | 'resolved'
    include_azure_comments: boolean
    include_management_notes: boolean
    include_prior_pending: boolean
    include_ai_analysis?: boolean
    format: 'pdf' | 'xlsx' | 'md'
  }) =>
    requestBlob('/projects/impediments/report/export', {
      method: 'POST',
      body: JSON.stringify({
        ...payload,
        organization: payload.organization && payload.organization !== 'all' ? payload.organization : null,
        scope_key: payload.scope_key || null,
      }),
    }),
  latestSprintAnalysis: (params: { scope_key: string; sprint_keys: string[] }) => {
    const query = new URLSearchParams({ scope_key: params.scope_key })
    params.sprint_keys.forEach((key) => query.append('sprint_keys', key))
    return request<{ report_id: number | null; status: string | null; generated_at: string | null }>(
      `/projects/sprint-analyses/latest?${query}`,
    )
  },
  createSprintAnalysis: (
    payload: {
      scope_key: string
      year: number
      month: number
      sprint_keys: string[]
    },
    organization?: AzureCollectionFilterValue,
  ) => {
    const query = new URLSearchParams()
    withProjectOrganization(query, organization)
    return request<SprintAnalysis>(`/projects/sprint-analyses?${query}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getSprintAnalysis: (id: number) => request<SprintAnalysis>(`/projects/sprint-analyses/${id}`),
  createExecutiveReport: (
    payload: {
      report_type: ProjectReportType
      year: number
      month: number
      scope_key?: string
      sprint_keys?: string[]
    },
    organization?: AzureCollectionFilterValue,
  ) => {
    const query = new URLSearchParams()
    withProjectOrganization(query, organization)
    return request<ExecutiveReport>(`/projects/executive-reports?${query}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
  getExecutiveReport: (id: number) => request<ExecutiveReport>(`/projects/executive-reports/${id}`),
  latestExecutiveReport: (params: {
    report_type: ProjectReportType
    year: number
    month: number
    scope_key?: string
    sprint_keys?: string[]
  }) => {
    const query = new URLSearchParams({
      report_type: params.report_type,
      year: String(params.year),
      month: String(params.month),
    })
    if (params.scope_key) query.set('scope_key', params.scope_key)
    params.sprint_keys?.forEach((key) => query.append('sprint_keys', key))
    return request<{ report: ExecutiveReport | null }>(`/projects/executive-reports/latest?${query}`)
  },
  timeEntryContext: () => request<TimeEntryContext>('/time-entries/context'),
  lookupTimeEntryStory: (story_id: number) =>
    request<TimeEntryStory>('/time-entries/story/lookup', {
      method: 'POST',
      body: JSON.stringify({ story_id }),
    }),
  searchTimeEntryStories: (project: string, query: string) =>
    request<TimeEntryStory[]>('/time-entries/story/search', {
      method: 'POST',
      body: JSON.stringify({ project, query }),
    }),
  saveTimeEntryStory: (story_id: number) =>
    request<TimeEntryContext>('/time-entries/story', {
      method: 'PUT',
      body: JSON.stringify({ story_id }),
    }),
  clearTimeEntryStory: () => request<void>('/time-entries/story', { method: 'DELETE' }),
  previewTimeEntry: (payload: TimeEntryDraft) =>
    request<TimeEntryPreview>('/time-entries/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  registerTimeEntry: (payload: TimeEntryDraft) =>
    request<TimeEntryRegistered>('/time-entries/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  timeEntryDay: (date: string) => request<TimeEntryDay>(`/time-entries/day?date=${date}`),
  lastTimeEntry: () => request<TimeEntryLast>('/time-entries/last'),
  improveTimeEntryDescription: (text: string) =>
    request<{ text: string }>('/time-entries/improve-description', {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  timeEntryCalendar: (year: number, month: number) =>
    request<TimeEntryCalendar>(`/time-entries/calendar?year=${year}&month=${month}`),
  timeEntryConference: (year: number, month: number) =>
    request<ConferenceReport>(`/time-entries/conference?year=${year}&month=${month}`),
  suggestTimeEntry: (payload: {
    categories: string[]
    text: string
    hours?: number | null
    existing_titles: string[]
  }) =>
    request<TimeEntrySuggestion>('/time-entries/suggest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  previewTimeEntryBatch: (payload: { confirm: boolean; items: TimeEntryDraft[] }) =>
    request<{ items: TimeEntryBatchItem[] }>('/time-entries/batch/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  registerTimeEntryBatch: (payload: { confirm: boolean; items: TimeEntryDraft[] }) =>
    request<TimeEntryBatchResult>('/time-entries/batch/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  timeEntryOperations: (params: {
    year?: number
    month?: number
    date?: string
    story_id?: number
    state?: string
    status?: string
  }) => {
    const query = new URLSearchParams()
    if (params.year) query.set('year', String(params.year))
    if (params.month) query.set('month', String(params.month))
    if (params.date) query.set('date', params.date)
    if (params.story_id) query.set('story_id', String(params.story_id))
    if (params.state) query.set('state', params.state)
    if (params.status) query.set('status', params.status)
    const suffix = query.toString() ? `?${query}` : ''
    return request<TimeEntryOperation[]>(`/time-entries/operations${suffix}`)
  },
  projectSprintDetail: (
    sprintKey: string,
    areaPath?: string,
    organization?: AzureCollectionFilterValue,
  ) => {
    const query = new URLSearchParams()
    if (areaPath) query.set('area_path', areaPath)
    withProjectOrganization(query, organization)
    const suffix = query.toString() ? `?${query}` : ''
    return request<ProjectSprintDetail>(
      `/projects/sprints/${encodeURIComponent(sprintKey)}${suffix}`,
    )
  },
  auditProfiles: () =>
    request<
      Array<{
        id: string
        label: string
        organization: string
        project: string
        work_item_type: string
        comment_strategy: 'history' | 'comments_api'
      }>
    >('/audit/issues/profiles'),
  auditStates: (organization: string, project: string, workItemType: string) => {
    const params = new URLSearchParams({
      organization,
      project,
      work_item_type: workItemType,
    })
    return request<string[]>(`/audit/issues/states?${params}`)
  },
  auditProjects: (organization: string) =>
    request<string[]>(`/audit/issues/projects?organization=${encodeURIComponent(organization)}`),
  auditPeople: (organization: string, name: string) =>
    request<IssueAuditPeople>(
      `/audit/issues/people?organization=${encodeURIComponent(organization)}&name=${encodeURIComponent(name)}`,
    ),
  listIssueAudits: () => request<IssueAuditSummary[]>('/audit/issues/queries'),
  createIssueAudit: (payload: {
    organization: string
    project: string
    work_item_type: string
    period_criterion: 'created' | 'changed'
    year: number
    comment_scope: 'all' | 'period'
    person_name: string
    person_identity_id?: string | null
    person_unique_name?: string | null
    requester?: string | null
    profile_id?: string | null
    state?: string | null
    period_start?: string | null
    period_end?: string | null
  }) => request<IssueAuditSummary>('/audit/issues/queries', { method: 'POST', body: JSON.stringify(payload) }),
  getIssueAudit: (id: number) => request<IssueAuditDetail>(`/audit/issues/queries/${id}`),
  cancelIssueAudit: (id: number) =>
    request<IssueAuditSummary>(`/audit/issues/queries/${id}/cancel`, { method: 'POST' }),
  retryIssueAudit: (id: number) =>
    request<IssueAuditSummary>(`/audit/issues/queries/${id}/retry`, { method: 'POST' }),
  backfillIssueAuditAllComments: (id: number) =>
    request<IssueAuditSummary>(`/audit/issues/queries/${id}/backfill-all-comments`, {
      method: 'POST',
      body: JSON.stringify({ confirm: true }),
    }),
  getIssueAuditExportReadiness: (id: number) =>
    request<{
      comments_analyzed: number
      comments_stored_full: number
      comments_stored_person: number
      comments_matched: number
      comments_storage_version: number
      issues_incomplete: number
      exportable_full: boolean
      message: string | null
      can_backfill: boolean
      query_status: string
    }>(`/audit/issues/queries/${id}/export-readiness`),
  issueAuditExportUrl: (id: number, options?: { includeAllDiscussions?: boolean }) => {
    const params = new URLSearchParams()
    if (options?.includeAllDiscussions) params.set('include_all_discussions', 'true')
    const query = params.toString()
    return `/api/audit/issues/queries/${id}/export${query ? `?${query}` : ''}`
  },
  selectIssueAuditIdentity: (
    id: number,
    payload: { identity_id?: string | null; unique_name?: string | null; display_name?: string | null },
  ) => request<IssueAuditDetail>(`/audit/issues/queries/${id}/identity`, { method: 'POST', body: JSON.stringify(payload) }),
  getIssueAuditValidation: (id: number) =>
    request<IssueAuditValidationRecord | null>(`/audit/issues/queries/${id}/validation`),
  runIssueAuditValidation: (id: number) =>
    request<IssueAuditValidationRecord>(`/audit/issues/queries/${id}/validate`, { method: 'POST' }),
  saveIssueAuditManualReview: (
    id: number,
    payload: {
      issue_id: number
      status: 'confere' | 'divergencia' | 'nao_verificado'
      real_comment_count?: number | null
      real_person_comment_count?: number | null
      divergence_type?: string | null
      notes?: string | null
      reviewer?: string | null
    },
  ) =>
    request<IssueAuditValidationRecord>(`/audit/issues/queries/${id}/validation/manual`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}
