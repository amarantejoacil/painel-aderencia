import { useEffect, useMemo, useRef, useState } from 'react'
import { FileText, Loader2, Search } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import type { AzureCollectionFilterValue } from '@/lib/azureCollectionFilter'
import { api, type ImpedimentReportSprint } from '@/lib/api'
import { formatDate } from '@/lib/format'

const SPRINT_STATUS: Record<string, string> = {
  planned: 'Planejada',
  active: 'Em andamento',
  closed: 'Encerrada',
}

type SituationChoice = 'all' | 'open' | 'resolved'

type Props = {
  open: boolean
  onClose: () => void
  year: number
  month: number
  organization: AzureCollectionFilterValue
  initialScopeKey: string
  projects: Array<{ scope_key: string; label: string }>
}

export function ImpedimentReportModal({
  open,
  onClose,
  year,
  month,
  organization,
  initialScopeKey,
  projects,
}: Props) {
  const [modalYear, setModalYear] = useState(year)
  const [modalMonth, setModalMonth] = useState(month)
  const [scopeFilter, setScopeFilter] = useState(initialScopeKey)
  const [sprints, setSprints] = useState<ImpedimentReportSprint[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [situation, setSituation] = useState<SituationChoice>('all')
  const [includeComments, setIncludeComments] = useState(true)
  const [includeNotes, setIncludeNotes] = useState(true)
  const [includePrior, setIncludePrior] = useState(false)
  const [includeAiAnalysis, setIncludeAiAnalysis] = useState(true)
  const [exportProgress, setExportProgress] = useState<string | null>(null)
  const [loadingSprints, setLoadingSprints] = useState(false)
  const [previewCount, setPreviewCount] = useState<number | null>(null)
  const [exporting, setExporting] = useState<'pdf' | 'xlsx' | 'md' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sprintSearchInput, setSprintSearchInput] = useState('')
  const [sprintSearch, setSprintSearch] = useState('')
  const listKey = useRef('')
  const preservedSelection = useRef<Set<string>>(new Set())

  const years = useMemo(() => [year - 1, year, year + 1], [year])
  const visibleSprints = useMemo(() => {
    if (!scopeFilter) return sprints
    return sprints.filter((item) => item.scope_key === scopeFilter)
  }, [scopeFilter, sprints])

  const filteredSprints = useMemo(() => {
    const term = sprintSearch.trim().toLocaleLowerCase('pt-BR')
    if (!term) return visibleSprints
    return visibleSprints.filter((item) => {
      const haystack = [item.name, item.initiative_label, item.team_project]
        .join(' ')
        .toLocaleLowerCase('pt-BR')
      return haystack.includes(term)
    })
  }, [visibleSprints, sprintSearch])

  useEffect(() => {
    const timer = window.setTimeout(() => setSprintSearch(sprintSearchInput.trim()), 250)
    return () => window.clearTimeout(timer)
  }, [sprintSearchInput])

  useEffect(() => {
    if (!open) return
    setModalYear(year)
    setModalMonth(month)
    setScopeFilter(initialScopeKey)
    setSprintSearchInput('')
    setSprintSearch('')
    preservedSelection.current = new Set()
  }, [open, year, month, initialScopeKey])

  useEffect(() => {
    if (!open) return
    const queryKey = `${modalYear}|${modalMonth}|${organization}|${scopeFilter || '*'}`
    if (listKey.current === queryKey) return
    setLoadingSprints(true)
    setError(null)
    api
      .impedimentReportSprints({
        year: modalYear,
        month: modalMonth,
        organization,
        scope_key: scopeFilter || undefined,
      })
      .then((payload) => {
        setSprints(payload.sprints)
        listKey.current = queryKey
        setSelected((current) => {
          const valid = new Set(payload.sprints.map((item) => item.sprint_key))
          const merged = new Set([...preservedSelection.current, ...current.filter((key) => valid.has(key))])
          if (merged.size === 0) {
            payload.default_sprint_keys.forEach((key) => merged.add(key))
          }
          return [...merged]
        })
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoadingSprints(false))
  }, [open, modalYear, modalMonth, organization, scopeFilter])

  useEffect(() => {
    if (!open || selected.length === 0) {
      setPreviewCount(null)
      return
    }
    const timer = window.setTimeout(() => {
      api
        .impedimentReportPreview({
          year: modalYear,
          month: modalMonth,
          organization,
          scope_key: scopeFilter || undefined,
          sprint_keys: selected,
          situation,
          include_azure_comments: includeComments,
          include_management_notes: includeNotes,
          include_prior_pending: includePrior,
        })
        .then((payload) => setPreviewCount(payload.impediment_count))
        .catch(() => setPreviewCount(null))
    }, 250)
    return () => window.clearTimeout(timer)
  }, [
    open,
    modalYear,
    modalMonth,
    organization,
    scopeFilter,
    selected,
    situation,
    includeComments,
    includeNotes,
    includePrior,
  ])

  function toggleSprint(key: string) {
    setSelected((current) => {
      const next = current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
      preservedSelection.current = new Set(next)
      return next
    })
  }

  function selectAllFiltered() {
    const keys = filteredSprints.map((item) => item.sprint_key)
    const next = new Set([...preservedSelection.current, ...keys])
    setSelected([...next])
    preservedSelection.current = next
  }

  function clearAllFiltered() {
    const inFilter = new Set(filteredSprints.map((item) => item.sprint_key))
    const next = selected.filter((key) => !inFilter.has(key))
    setSelected(next)
    preservedSelection.current = new Set(next)
  }

  async function exportReport(format: 'pdf' | 'xlsx' | 'md') {
    setExporting(format)
    setError(null)
    setExportProgress(null)
    let progressTimers: number[] = []
    if (includeAiAnalysis && (format === 'pdf' || format === 'md')) {
      setExportProgress('Consolidando impedimentos selecionados…')
      progressTimers.push(
        window.setTimeout(() => setExportProgress('Gerando análise inteligente por sistema…'), 600),
      )
      progressTimers.push(
        window.setTimeout(
          () => setExportProgress(format === 'pdf' ? 'Preparando relatório PDF…' : 'Preparando relatório Markdown…'),
          4500,
        ),
      )
    } else if (format === 'pdf') {
      setExportProgress('Preparando relatório PDF…')
    }
    try {
      const blob = await api.exportImpedimentReport({
        year: modalYear,
        month: modalMonth,
        organization,
        scope_key: scopeFilter || undefined,
        sprint_keys: selected,
        situation,
        include_azure_comments: includeComments,
        include_management_notes: includeNotes,
        include_prior_pending: includePrior,
        include_ai_analysis: format === 'pdf' || format === 'md' ? includeAiAnalysis : false,
        format,
      })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      const ext = format === 'pdf' ? 'pdf' : format === 'xlsx' ? 'xlsx' : 'md'
      anchor.download = `relatorio-impedimentos-${modalYear}-${String(modalMonth).padStart(2, '0')}.${ext}`
      anchor.click()
      URL.revokeObjectURL(url)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível gerar o relatório.')
    } finally {
      progressTimers.forEach((timer) => window.clearTimeout(timer))
      setExporting(null)
      setExportProgress(null)
    }
  }

  if (!open) return null

  const grouped = filteredSprints.reduce<Record<string, ImpedimentReportSprint[]>>((acc, item) => {
    const key = item.initiative_label || item.scope_key
    acc[key] = acc[key] || []
    acc[key].push(item)
    return acc
  }, {})

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4" role="dialog" aria-modal="true">
      <Card className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden p-0 shadow-xl">
        <div className="border-b border-line px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-lg font-semibold">Gerar relatório de impedimentos</h3>
              <p className="text-sm text-muted">Selecione as sprints que deseja incluir no relatório.</p>
            </div>
            <button type="button" className="text-sm text-muted hover:text-ink" onClick={onClose}>
              Fechar
            </button>
          </div>
        </div>
        <div className="space-y-4 overflow-y-auto px-5 py-4">
          {error ? <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}
          <div className="flex flex-wrap gap-3">
            <label className="text-sm">
              <span className="text-xs font-medium text-muted">Mês</span>
              <select
                className="mt-1 h-10 w-full min-w-[7rem] rounded-md border border-line bg-white px-2 text-sm"
                value={modalMonth}
                onChange={(event) => setModalMonth(Number(event.target.value))}
              >
                {Array.from({ length: 12 }, (_, index) => index + 1).map((value) => (
                  <option key={value} value={value}>
                    {new Date(2026, value - 1, 1).toLocaleDateString('pt-BR', { month: 'long' })}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              <span className="text-xs font-medium text-muted">Ano</span>
              <select
                className="mt-1 h-10 w-full min-w-[6rem] rounded-md border border-line bg-white px-2 text-sm"
                value={modalYear}
                onChange={(event) => setModalYear(Number(event.target.value))}
              >
                {years.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              <span className="text-xs font-medium text-muted">Projeto</span>
              <select
                className="mt-1 h-10 w-full min-w-[12rem] rounded-md border border-line bg-white px-2 text-sm"
                value={scopeFilter}
                onChange={(event) => setScopeFilter(event.target.value)}
              >
                <option value="">Todos</option>
                {projects.map((project) => (
                  <option key={project.scope_key} value={project.scope_key}>
                    {project.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div>
            <label className="block text-sm">
              <span className="text-xs font-medium text-muted">Filtrar por descrição da sprint</span>
              <div className="relative mt-1">
                <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                <input
                  type="search"
                  className="h-10 w-full rounded-md border border-line bg-white py-2 pl-9 pr-3 text-sm"
                  placeholder="Ex.: novembro, Sprint 2, Arrecadação…"
                  value={sprintSearchInput}
                  onChange={(event) => setSprintSearchInput(event.target.value)}
                  aria-label="Filtrar sprints por descrição"
                />
              </div>
            </label>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-medium">
                Sprints
                {sprintSearch ? (
                  <span className="ml-2 text-xs font-normal text-muted">
                    {filteredSprints.length} de {visibleSprints.length} no filtro
                  </span>
                ) : null}
              </p>
              <div className="flex flex-wrap gap-2 text-sm">
                <button
                  type="button"
                  className="text-accent hover:underline disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={filteredSprints.length === 0}
                  onClick={selectAllFiltered}
                >
                  {sprintSearch ? 'Selecionar todas do filtro' : 'Selecionar todas'}
                </button>
                <span className="text-muted">·</span>
                <button
                  type="button"
                  className="text-accent hover:underline disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={filteredSprints.length === 0}
                  onClick={clearAllFiltered}
                >
                  {sprintSearch ? 'Desmarcar todas do filtro' : 'Desmarcar todas'}
                </button>
              </div>
            </div>
            {loadingSprints ? (
              <p className="mt-3 text-sm text-muted">Carregando sprints…</p>
            ) : (
              <div className="mt-2 max-h-56 space-y-4 overflow-y-auto rounded-lg border border-line p-3">
                {Object.entries(grouped).map(([label, rows]) => (
                  <div key={label}>
                    <p className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</p>
                    <ul className="mt-2 space-y-2">
                      {rows.map((sprint) => (
                        <li key={sprint.sprint_key}>
                          <label className="flex cursor-pointer gap-2 rounded-md border border-transparent px-2 py-1.5 hover:border-line">
                            <input
                              type="checkbox"
                              className="mt-1"
                              checked={selected.includes(sprint.sprint_key)}
                              onChange={() => toggleSprint(sprint.sprint_key)}
                            />
                            <span className="text-sm">
                              <span className="font-medium">{sprint.name}</span>
                              <span className="mt-0.5 block text-xs text-muted">
                                {formatDate(sprint.start_date)} — {formatDate(sprint.finish_date)} ·{' '}
                                {SPRINT_STATUS[sprint.status] ?? sprint.status} · {sprint.impediment_count}{' '}
                                impedimento(s)
                              </span>
                            </span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
                {filteredSprints.length === 0 ? (
                  <p className="text-sm text-muted">
                    {sprintSearch
                      ? `Nenhuma sprint contém “${sprintSearch}” na descrição.`
                      : 'Nenhuma sprint encontrada para o filtro.'}
                  </p>
                ) : null}
              </div>
            )}
            {selected.length > 0 ? (
              <p className="mt-2 text-xs text-muted">
                Selecionadas no relatório: {selected.length} sprint(s)
                {sprintSearch && filteredSprints.length > 0
                  ? ` · ${filteredSprints.filter((item) => selected.includes(item.sprint_key)).length} visíveis no filtro atual`
                  : ''}
                {previewCount != null ? ` · ${previewCount} impedimento(s)` : ''}
              </p>
            ) : null}
          </div>

          <fieldset>
            <legend className="text-sm font-medium">Situação dos impedimentos</legend>
            <div className="mt-2 flex flex-wrap gap-3 text-sm">
              {(
                [
                  ['all', 'Todos os impedimentos'],
                  ['open', 'Somente pendentes e em acompanhamento'],
                  ['resolved', 'Somente resolvidos'],
                ] as const
              ).map(([value, label]) => (
                <label key={value} className="inline-flex items-center gap-2">
                  <input
                    type="radio"
                    name="impediment-report-situation"
                    checked={situation === value}
                    onChange={() => setSituation(value)}
                  />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend className="text-sm font-medium">Informações complementares</legend>
            <div className="mt-2 space-y-2 text-sm">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={includeComments} onChange={(e) => setIncludeComments(e.target.checked)} />
                Incluir comentários originais do Azure
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={includeNotes} onChange={(e) => setIncludeNotes(e.target.checked)} />
                Incluir observações gerenciais e devolutivas
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={includePrior} onChange={(e) => setIncludePrior(e.target.checked)} />
                Incluir pendências de períodos anteriores
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={includeAiAnalysis}
                  onChange={(e) => setIncludeAiAnalysis(e.target.checked)}
                />
                Incluir análise inteligente por sistema (IA)
              </label>
            </div>
          </fieldset>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4">
          {exportProgress ? (
            <p className="text-xs font-medium text-accent" role="status">
              {exportProgress}
            </p>
          ) : null}
          <p className="text-xs text-muted">
            {selected.length === 0
              ? 'Selecione ao menos uma sprint para gerar.'
              : `${selected.length} sprint(s) · ${previewCount ?? '…'} impedimento(s)`}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>
              Cancelar
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={selected.length === 0 || exporting !== null}
              onClick={() => void exportReport('md')}
            >
              {exporting === 'md' ? <Loader2 size={16} className="animate-spin" /> : null}
              Markdown
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={selected.length === 0 || exporting !== null}
              onClick={() => void exportReport('xlsx')}
            >
              {exporting === 'xlsx' ? <Loader2 size={16} className="animate-spin" /> : null}
              Excel
            </Button>
            <Button
              type="button"
              disabled={selected.length === 0 || exporting !== null}
              onClick={() => void exportReport('pdf')}
            >
              {exporting === 'pdf' ? <Loader2 size={16} className="animate-spin" /> : <FileText size={16} />}
              PDF
            </Button>
          </div>
        </div>
      </Card>
    </div>
  )
}