import { useEffect, useState, type ReactNode } from 'react'
import {
  Calendar,
  CircleAlert,
  CircleCheck,
  Clock3,
  ExternalLink,
  FolderKanban,
  Hourglass,
  Layers,
  ListChecks,
  MessageSquare,
  FileText,
  RefreshCw,
  Search,
  SquareKanban,
  Trash2,
  UserRound,
} from 'lucide-react'
import { AzureCollectionFilter } from '@/components/AzureCollectionFilter'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { useAzureCollectionFilter } from '@/hooks/useAzureCollectionFilter'
import {
  api,
  type ImpedimentDashboard,
  type ImpedimentItem,
  type ImpedimentSituation,
  type ImpedimentSync,
} from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { ImpedimentReportModal } from '@/pages/projects/impediments/ImpedimentReportModal'
import { cn } from '@/lib/utils'

type HistoryRow = { id: number; created_at: string; kind: string; actor: string | null; message: string }

const SITUATIONS: Array<{ value: ImpedimentSituation; label: string }> = [
  { value: 'all', label: 'Todos' },
  { value: 'open', label: 'Abertos' },
  { value: 'pending', label: 'Pendentes' },
  { value: 'tracking', label: 'Em acompanhamento' },
  { value: 'resolved', label: 'Resolvidos' },
  { value: 'discarded', label: 'Descartados' },
]

const STATUS_LABEL: Record<string, string> = {
  completed: 'Completa',
  partial: 'Parcial',
  failed: 'Falhou',
  running: 'Em andamento',
  pending: 'Na fila',
}

function cuiabaYearMonth() {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Cuiaba',
    year: 'numeric',
    month: '2-digit',
  }).format(new Date())
  const [year, month] = parts.split('-').map(Number)
  return { year, month }
}

function monthName(month: number) {
  return new Date(2026, month - 1, 1).toLocaleDateString('pt-BR', { month: 'long' })
}

function daysText(value: number | null) {
  if (value == null) return '—'
  const amount = value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })
  return `${amount} ${value === 1 ? 'dia' : 'dias'}`
}

function openLabel(days: number | null) {
  if (days == null) return '—'
  return `${days} ${days === 1 ? 'dia' : 'dias'} em aberto`
}

export function ImpedimentsPage() {
  const initial = cuiabaYearMonth()
  const collection = useAzureCollectionFilter()
  const [year, setYear] = useState(initial.year)
  const [month, setMonth] = useState(initial.month)
  const [scopeKey, setScopeKey] = useState('')
  const [sprintName, setSprintName] = useState('')
  const [situation, setSituation] = useState<ImpedimentSituation>('open')
  const [highlight, setHighlight] = useState<ImpedimentSituation | 'impacted' | null>(null)
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [prior, setPrior] = useState(false)
  const [data, setData] = useState<ImpedimentDashboard | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [liveSync, setLiveSync] = useState<ImpedimentSync | null>(null)
  const [activeSyncId, setActiveSyncId] = useState<number | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [noteFor, setNoteFor] = useState<number | null>(null)
  const [note, setNote] = useState('')
  const [replyFor, setReplyFor] = useState<number | null>(null)
  const [reply, setReply] = useState('')
  const [historyFor, setHistoryFor] = useState<ImpedimentItem | null>(null)
  const [historyRows, setHistoryRows] = useState<HistoryRow[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [reportOpen, setReportOpen] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(searchInput.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  async function load() {
    setLoading(true)
    setError(null)
    try {
      const payload = await api.impedimentDashboard({
        year,
        month,
        organization: collection.value,
        scope_key: scopeKey,
        sprint_name: sprintName,
        situation,
        q: search,
        prior,
      })
      setData(payload)
      const sync = payload.sync
      if (sync && (sync.status === 'running' || sync.status === 'pending')) {
        setActiveSyncId(sync.id)
        setLiveSync(sync)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível carregar os impedimentos.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [year, month, collection.value, scopeKey, sprintName, situation, search, prior])

  useEffect(() => {
    if (!activeSyncId) return
    let stop = false
    const timer = window.setInterval(async () => {
      try {
        const run = await api.impedimentSync(activeSyncId)
        if (stop) return
        setLiveSync(run)
        if (run.status === 'completed' || run.status === 'partial' || run.status === 'failed') {
          setActiveSyncId(null)
          const payload = await api.impedimentDashboard({
            year,
            month,
            organization: collection.value,
            scope_key: scopeKey,
            sprint_name: sprintName,
            situation,
            q: search,
            prior,
          })
          if (!stop) setData(payload)
        }
      } catch {
        if (!stop) setActiveSyncId(null)
      }
    }, 1500)
    return () => {
      stop = true
      window.clearInterval(timer)
    }
  }, [activeSyncId, year, month, collection.value, scopeKey, sprintName, situation, search, prior])

  const sync = liveSync && data?.sync?.id === liveSync.id ? liveSync : liveSync && activeSyncId === liveSync.id ? liveSync : data?.sync
  const running = sync?.status === 'running' || sync?.status === 'pending'
  const indicators = data?.indicators
  const years = [initial.year - 1, initial.year, initial.year + 1]

  function chooseSituation(next: ImpedimentSituation, card: ImpedimentSituation | 'impacted') {
    setSituation(next)
    setHighlight(card)
  }

  async function startSync() {
    setError(null)
    try {
      const run = await api.syncImpediments({ year, month, organization: collection.value })
      setLiveSync(run)
      setActiveSyncId(run.id)
    } catch (err) {
      const detail = err as Error & { detail?: { id?: number } }
      if (detail.detail?.id) {
        setActiveSyncId(detail.detail.id)
        return
      }
      setError(err instanceof Error ? err.message : 'Não foi possível sincronizar.')
    }
  }

  async function act(id: number, action: () => Promise<unknown>) {
    setBusyId(id)
    setError(null)
    try {
      await action()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível atualizar o impedimento.')
    } finally {
      setBusyId(null)
    }
  }

  async function openHistory(item: ImpedimentItem) {
    setHistoryFor(item)
    setHistoryRows([])
    setHistoryError(null)
    setHistoryLoading(true)
    try {
      const payload = await api.impedimentHistory(item.id)
      setHistoryRows(payload.items)
    } catch (err) {
      setHistoryError(err instanceof Error ? err.message : 'Não foi possível carregar o histórico.')
    } finally {
      setHistoryLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-accent">Acompanhamento de Projetos</p>
          <h2 className="text-2xl font-semibold">Central de Impedimentos</h2>
          <p className="mt-1 max-w-3xl text-sm text-muted">
            Visão consolidada dos impedimentos identificados nas sprints ativas dos projetos.
          </p>
        </div>
        <div className="lg:text-right">
          <div className="flex flex-wrap justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setReportOpen(true)}>
              <FileText size={16} />
              Gerar relatório
            </Button>
            <Button type="button" onClick={() => void startSync()} disabled={running}>
              <RefreshCw size={16} className={running ? 'animate-spin' : undefined} />
              {running ? 'Sincronizando…' : 'Sincronizar impedimentos'}
            </Button>
          </div>
          <p className="mt-2 text-xs text-muted">
            {sync?.finished_at || sync?.created_at
              ? `Última sincronização: ${formatDateTime(sync.finished_at || sync.created_at || '')}`
              : 'Nenhuma sincronização realizada neste período.'}
          </p>
          {sync ? (
            <p
              className={cn(
                'text-xs font-medium',
                sync.status === 'failed' ? 'text-red-700' : sync.status === 'partial' ? 'text-amber-700' : 'text-muted',
              )}
            >
              {STATUS_LABEL[sync.status] ?? sync.status}
              {running && sync.progress?.current_label
                ? ` · ${sync.progress.current_label} (${sync.progress.completed ?? 0}/${sync.progress.total ?? 0})`
                : ''}
            </p>
          ) : null}
        </div>
      </div>

      {error ? <Card className="border-red-200 bg-red-50 p-4 text-sm text-red-900">{error}</Card> : null}
      {sync?.error_message ? <Card className="border-red-200 bg-red-50 p-4 text-sm text-red-900">{sync.error_message}</Card> : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Metric
          label="Total de impedimentos"
          value={indicators?.total}
          icon={Layers}
          tone="slate"
          active={highlight === 'all'}
          onClick={() => chooseSituation('all', 'all')}
        />
        <Metric
          label="Pendentes"
          value={indicators?.pending}
          icon={CircleAlert}
          tone="red"
          active={highlight === 'pending'}
          onClick={() => chooseSituation('pending', 'pending')}
        />
        <Metric
          label="Em acompanhamento"
          value={indicators?.tracking}
          icon={Clock3}
          tone="amber"
          active={highlight === 'tracking'}
          onClick={() => chooseSituation('tracking', 'tracking')}
        />
        <Metric
          label="Resolvidos"
          value={indicators?.resolved}
          icon={CircleCheck}
          tone="green"
          active={highlight === 'resolved'}
          onClick={() => chooseSituation('resolved', 'resolved')}
        />
        <Metric
          label="Projetos impactados"
          value={indicators?.impacted_projects}
          icon={FolderKanban}
          tone="blue"
          active={highlight === 'impacted'}
          onClick={() => chooseSituation('open', 'impacted')}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.45fr)_minmax(18rem,0.8fr)]">
        <Card className="p-4">
          <h3 className="text-base font-semibold">Impedimentos por projeto</h3>
          <div className="mt-4 space-y-3">
            {data?.by_project.length ? (
              data.by_project.map((project) => (
                <button
                  key={project.scope_key}
                  type="button"
                  className="flex w-full items-center gap-3 text-left"
                  onClick={() => setScopeKey((current) => (current === project.scope_key ? '' : project.scope_key))}
                >
                  <span className="w-32 shrink-0 truncate text-sm font-medium" title={project.label}>
                    {project.label}
                  </span>
                  <span className="flex h-7 min-w-0 flex-1 overflow-hidden rounded-md bg-paper">
                    <BarSegment value={project.pending} total={project.total} className="bg-red-500" />
                    <BarSegment value={project.tracking} total={project.total} className="bg-amber-400" />
                    <BarSegment value={project.resolved} total={project.total} className="bg-emerald-600" />
                  </span>
                  <span className="w-6 text-right text-sm font-semibold">{project.total}</span>
                </button>
              ))
            ) : (
              <p className="text-sm text-muted">Nenhum impedimento persistido para o recorte selecionado.</p>
            )}
          </div>
          <div className="mt-4 flex flex-wrap gap-4 text-xs text-muted">
            <Legend color="bg-red-500" label="Pendente" />
            <Legend color="bg-amber-400" label="Em acompanhamento" />
            <Legend color="bg-emerald-600" label="Resolvido" />
          </div>
        </Card>

        <Card className="p-4">
          <h3 className="text-base font-semibold">Indicadores de acompanhamento</h3>
          <dl className="mt-3 divide-y divide-line text-sm">
            <FollowUp icon={Clock3} label="Tempo médio de resolução" value={daysText(data?.follow_up.avg_resolution_days ?? null)} />
            <FollowUp icon={Hourglass} label="Impedimento mais antigo" value={daysText(data?.follow_up.oldest_open_days ?? null)} />
            <FollowUp
              icon={ListChecks}
              label="Sprints analisadas"
              value={data?.follow_up.sprints_analyzed == null ? '—' : String(data.follow_up.sprints_analyzed)}
            />
            <FollowUp
              icon={SquareKanban}
              label="Work items com impedimento"
              value={data ? String(data.follow_up.work_items_with_impediment) : '—'}
            />
          </dl>
        </Card>
      </div>

      <Card className="p-3">
        <div className="flex flex-wrap items-end gap-3">
          <Filter label="Mês">
            <select className={fieldClass} value={month} onChange={(event) => setMonth(Number(event.target.value))}>
              {Array.from({ length: 12 }, (_, index) => (
                <option key={index + 1} value={index + 1}>
                  {monthName(index + 1)}
                </option>
              ))}
            </select>
          </Filter>
          <Filter label="Ano">
            <select className={fieldClass} value={year} onChange={(event) => setYear(Number(event.target.value))}>
              {years.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </Filter>
          <div className="min-w-[12rem]">
            <AzureCollectionFilter
              value={collection.value}
              onChange={(value) => {
                collection.setValue(value)
                setScopeKey('')
                setSprintName('')
              }}
            />
          </div>
          <Filter label="Projeto">
            <select className={fieldClass} value={scopeKey} onChange={(event) => setScopeKey(event.target.value)}>
              <option value="">Todos</option>
              {data?.options.projects.map((project) => (
                <option key={project.scope_key} value={project.scope_key}>
                  {project.label}
                </option>
              ))}
            </select>
          </Filter>
          <Filter label="Sprint">
            <select className={fieldClass} value={sprintName} onChange={(event) => setSprintName(event.target.value)}>
              <option value="">Todas</option>
              {data?.options.sprints.map((sprint) => (
                <option key={sprint} value={sprint}>
                  {sprint}
                </option>
              ))}
            </select>
          </Filter>
          <Filter label="Situação">
            <select
              className={fieldClass}
              value={situation}
              onChange={(event) => {
                setSituation(event.target.value as ImpedimentSituation)
                setHighlight(null)
              }}
            >
              {SITUATIONS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </Filter>
          <label className="min-w-[16rem] flex-1">
            <span className="sr-only">Buscar por ID, título ou comentário</span>
            <span className="relative block">
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
              <input
                className="h-10 w-full rounded-md border border-line bg-white pl-9 pr-3 text-sm"
                placeholder="Buscar por ID, título ou comentário"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
              />
            </span>
          </label>
          <label className="mb-2 inline-flex items-center gap-2 text-sm">
            <input type="checkbox" checked={prior} onChange={(event) => setPrior(event.target.checked)} />
            Pendências de períodos anteriores
          </label>
        </div>
      </Card>

      {sync?.summary ? <SyncSummary sync={sync} /> : null}

      <div>
        <p className="text-sm font-semibold">
          {loading && !data ? 'Carregando impedimentos…' : `${data?.total_found ?? 0} impedimentos encontrados`}
        </p>
        <div className="mt-3 space-y-3">
          {data?.items.map((item) => (
            <ImpedimentCard
              key={item.id}
              item={item}
              busy={busyId === item.id}
              noteOpen={noteFor === item.id}
              note={note}
              onNoteChange={setNote}
              onToggleNote={() => {
                setNoteFor((current) => (current === item.id ? null : item.id))
                setReplyFor(null)
                setNote('')
              }}
              onToggleReply={() => {
                setReplyFor((current) => (current === item.id ? null : item.id))
                setNoteFor(null)
                setReply('')
              }}
              replyOpen={replyFor === item.id}
              reply={replyFor === item.id ? reply : ''}
              onReplyChange={setReply}
              onSendReply={() =>
                void act(item.id, async () => {
                  await api.replyImpedimentOnAzure(item.id, reply)
                  setReplyFor(null)
                  setReply('')
                })
              }
              onResolve={() =>
                void act(item.id, () => api.resolveImpediment(item.id, noteFor === item.id ? note : undefined))
              }
              onTrack={() => void act(item.id, () => api.trackImpediment(item.id))}
              onReopen={() => void act(item.id, () => api.reopenImpediment(item.id))}
              onDiscard={() => {
                if (
                  !window.confirm(
                    'Marcar este registro como não impedimento? Ele não voltará nas próximas sincronizações.',
                  )
                ) {
                  return
                }
                void act(item.id, () => api.discardImpediment(item.id))
              }}
              onSaveNote={() =>
                void act(item.id, async () => {
                  await api.observeImpediment(item.id, note)
                  setNoteFor(null)
                  setNote('')
                })
              }
              onHistory={() => void openHistory(item)}
            />
          ))}
          {data && data.items.length === 0 ? (
            <Card className="p-4 text-sm text-muted">
              {prior
                ? 'Não há pendências abertas de períodos anteriores para os filtros selecionados.'
                : 'Nenhum impedimento encontrado para os filtros selecionados. Sincronize para consultar as sprints elegíveis no Azure DevOps.'}
            </Card>
          ) : null}
        </div>
      </div>

      <ImpedimentReportModal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        year={year}
        month={month}
        organization={collection.value}
        initialScopeKey={scopeKey}
        projects={data?.options.projects ?? []}
      />

      {historyFor ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4" role="dialog" aria-modal="true">
          <div className="max-h-[80vh] w-full max-w-lg overflow-y-auto rounded-xl bg-white p-5 shadow-lg">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-lg font-semibold">Histórico de acompanhamento</h3>
                <p className="text-sm text-muted">
                  #{historyFor.work_item_id} · {historyFor.work_item_title}
                </p>
              </div>
              <button type="button" className="text-sm text-muted hover:text-ink" onClick={() => setHistoryFor(null)}>
                Fechar
              </button>
            </div>
            {historyError ? <p className="mt-4 text-sm text-red-700">{historyError}</p> : null}
            <ol className="mt-4 space-y-3">
              {historyRows.map((row) => (
                <li key={row.id} className="border-l-2 border-line pl-3">
                  <p className="text-sm">{row.message}</p>
                  <p className="text-xs text-muted">
                    {formatDateTime(row.created_at)}
                    {row.actor ? ` · ${row.actor}` : ''}
                  </p>
                </li>
              ))}
              {historyLoading ? <li className="text-sm text-muted">Carregando histórico…</li> : null}
              {!historyLoading && !historyError && historyRows.length === 0 ? (
                <li className="text-sm text-muted">Nenhum evento registrado.</li>
              ) : null}
            </ol>
          </div>
        </div>
      ) : null}
    </div>
  )
}

const fieldClass = 'mt-1 h-10 w-full min-w-[8.5rem] rounded-md border border-line bg-white px-2 text-sm'

function Filter({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="min-w-[8.5rem]">
      <span className="text-xs font-medium text-muted">{label}</span>
      {children}
    </label>
  )
}

function Metric({
  label,
  value,
  icon: Icon,
  tone,
  active,
  onClick,
}: {
  label: string
  value: number | undefined
  icon: typeof Layers
  tone: 'slate' | 'red' | 'amber' | 'green' | 'blue'
  active: boolean
  onClick: () => void
}) {
  const toneClass = {
    slate: 'bg-slate-100 text-slate-600',
    red: 'bg-red-50 text-red-600',
    amber: 'bg-amber-50 text-amber-600',
    green: 'bg-emerald-50 text-emerald-700',
    blue: 'bg-sky-50 text-sky-700',
  }[tone]
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'flex items-center gap-3 rounded-xl border border-line bg-white p-4 text-left shadow-sm',
        active && 'ring-2 ring-accent',
      )}
    >
      <span className={cn('grid h-10 w-10 shrink-0 place-items-center rounded-lg', toneClass)}>
        <Icon size={18} />
      </span>
      <span>
        <span className="block text-sm text-muted">{label}</span>
        <span className="block text-2xl font-semibold leading-tight">{value ?? '—'}</span>
      </span>
    </button>
  )
}

function BarSegment({ value, total, className }: { value: number; total: number; className: string }) {
  if (!value || !total) return null
  const width = `${(value / total) * 100}%`
  return (
    <span className={cn('flex h-full items-center justify-center text-xs font-semibold text-white', className)} style={{ width }}>
      {width.startsWith('0') || Number.parseFloat(width) < 12 ? '' : value}
    </span>
  )
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cn('h-2.5 w-2.5 rounded-sm', color)} />
      {label}
    </span>
  )
}

function FollowUp({ icon: Icon, label, value }: { icon: typeof Clock3; label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <dt className="inline-flex items-center gap-2 text-muted">
        <Icon size={15} />
        {label}
      </dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  )
}

function SyncSummary({ sync }: { sync: ImpedimentSync }) {
  const summary = sync.summary
  if (!summary) return null
  const failures = summary.failures?.length ? summary.failures : summary.projects_failed || []
  return (
    <Card className={cn('p-4 text-sm', sync.status === 'partial' || failures.length ? 'border-amber-200 bg-amber-50' : '')}>
      <p className="font-medium">
        {sync.status === 'partial'
          ? 'Sincronização parcial. Os impedimentos já persistidos foram preservados.'
          : sync.status === 'failed'
            ? 'A sincronização não foi concluída.'
            : 'Resumo da sincronização'}
      </p>
      <p className="mt-1 text-muted">
        {(summary.projects_consulted || []).length} projetos consultados · {summary.sprints_analyzed ?? 0} sprints ·{' '}
        {summary.work_items_analyzed ?? 0} work items · {summary.comments_analyzed ?? 0} comentários ·{' '}
        {summary.new_impediments ?? 0} novos · {summary.updated_impediments ?? 0} atualizados · {summary.recurrences ?? 0}{' '}
        possíveis reincidências
      </p>
      {failures.length ? (
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {failures.map((item) => (
            <li key={`${item.label}-${item.message}`}>
              {item.label}: {item.message}
            </li>
          ))}
        </ul>
      ) : null}
      {summary.notes?.length ? (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-muted">
          {summary.notes.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : null}
    </Card>
  )
}

function ImpedimentCard({
  item,
  busy,
  noteOpen,
  note,
  onNoteChange,
  onToggleNote,
  onResolve,
  onTrack,
  onReopen,
  onDiscard,
  onSaveNote,
  onHistory,
  onToggleReply,
  replyOpen,
  reply,
  onReplyChange,
  onSendReply,
}: {
  item: ImpedimentItem
  busy: boolean
  noteOpen: boolean
  note: string
  onNoteChange: (value: string) => void
  onToggleNote: () => void
  onResolve: () => void
  onTrack: () => void
  onReopen: () => void
  onDiscard: () => void
  onSaveNote: () => void
  onHistory: () => void
  onToggleReply: () => void
  replyOpen: boolean
  reply: string
  onReplyChange: (value: string) => void
  onSendReply: () => void
}) {
  const resolved = item.management_status === 'resolved'
  const tracking = item.management_status === 'tracking'
  const discarded = item.management_status === 'discarded'
  const canReplyAzure = !discarded && item.source_kind === 'comment'
  const palette = discarded
    ? { tag: 'border-line bg-paper text-muted', box: 'border-line bg-paper', days: 'text-muted' }
    : resolved
      ? { tag: 'border-emerald-200 bg-emerald-50 text-emerald-800', box: 'border-emerald-100 bg-emerald-50', days: 'text-emerald-700' }
      : tracking
        ? { tag: 'border-amber-200 bg-amber-50 text-amber-800', box: 'border-amber-100 bg-amber-50', days: 'text-amber-700' }
        : { tag: 'border-red-200 bg-red-50 text-red-700', box: 'border-red-100 bg-red-50', days: 'text-red-600' }
  const tag = discarded
    ? 'NÃO É IMPEDIMENTO'
    : resolved
      ? 'RESOLVIDO'
      : tracking
        ? 'EM ACOMPANHAMENTO'
        : 'IMPEDIMENTO PENDENTE'
  const sprint =
    item.current_sprint_name && item.current_sprint_name !== item.sprint_name
      ? `${item.sprint_name ?? 'Sprint'} · atual: ${item.current_sprint_name}`
      : item.sprint_name

  return (
    <article className="rounded-xl border border-line bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <span className={cn('inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold', palette.tag)}>
            {discarded ? (
              <Trash2 size={13} />
            ) : resolved ? (
              <CircleCheck size={13} />
            ) : tracking ? (
              <Clock3 size={13} />
            ) : (
              <CircleAlert size={13} />
            )}
            {tag}
          </span>
          {item.azure_replied ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-900">
              <MessageSquare size={13} />
              DEVOLUTIVA ENVIADA
            </span>
          ) : null}
          <h3 className="text-base font-semibold">
            #{item.work_item_id} – {item.work_item_title || 'Sem título'}
          </h3>
        </div>
        <p className={cn('text-sm font-medium', palette.days)}>
          {discarded
            ? 'Descartado pelo gestor'
            : resolved && item.resolved_at
              ? `Resolvido em ${formatDateTime(item.resolved_at)}`
              : openLabel(item.days_open)}
        </p>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        <span className="inline-flex items-center gap-1">
          <FolderKanban size={14} /> {item.initiative_label}
        </span>
        {sprint ? (
          <span className="inline-flex items-center gap-1">
            <Calendar size={14} /> {sprint}
          </span>
        ) : null}
        <span className="inline-flex items-center gap-1">
          <UserRound size={14} /> {item.comment_author || 'Autor não identificado'}
        </span>
        {item.comment_created_at ? (
          <span className="inline-flex items-center gap-1">
            <Calendar size={14} /> {formatDateTime(item.comment_created_at)}
          </span>
        ) : null}
      </div>
      {item.parent_work_item_id ? (
        <p className="mt-1 text-xs text-muted">
          {item.work_item_type || 'Task'} vinculada à história #{item.parent_work_item_id}
          {item.parent_title ? ` · ${item.parent_title}` : ''}
        </p>
      ) : null}
      {item.azure_replied ? (
        <p className="mt-2 text-sm text-sky-900">
          Devolutiva publicada no Azure
          {item.azure_reply_at ? ` em ${formatDateTime(item.azure_reply_at)}` : ''}
          {item.azure_reply_by ? ` · ${item.azure_reply_by}` : ''}
        </p>
      ) : null}
      {item.recurrence_suspected ? (
        <p className="mt-2 text-sm text-amber-800">
          Possível reincidência identificada. A situação definida pelo gestor não foi alterada automaticamente.
        </p>
      ) : null}
      {item.azure_status === 'resolved_in_source' && !resolved ? (
        <p className="mt-2 text-sm text-emerald-800">
          Há evidência de resolução no Azure DevOps. A confirmação permanece com o gestor.
        </p>
      ) : null}
      <div className={cn('mt-3 rounded-lg border px-3 py-2 text-sm', palette.box)}>
        <p className="text-xs font-semibold">Comentário (Azure DevOps)</p>
        <p className="mt-1 whitespace-pre-wrap text-ink">{item.comment_text}</p>
      </div>
      {resolved && item.resolved_by ? (
        <p className="mt-2 text-sm text-muted">Confirmado por {item.resolved_by}</p>
      ) : null}
      {item.latest_observation ? (
        <p className="mt-2 text-sm">
          <span className="font-medium">Observação:</span> {item.latest_observation}
          {item.latest_observation_by ? <span className="text-muted"> — {item.latest_observation_by}</span> : null}
          {item.latest_observation_at ? (
            <span className="text-muted"> · {formatDateTime(item.latest_observation_at)}</span>
          ) : null}
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {discarded ? (
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={onReopen}>
            Restaurar
          </Button>
        ) : resolved ? (
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={onReopen}>
            Reabrir
          </Button>
        ) : (
          <>
            <Button type="button" size="sm" disabled={busy} onClick={onResolve}>
              <CircleCheck size={15} /> Marcar como resolvido
            </Button>
            {tracking ? null : (
              <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={onTrack}>
                Em acompanhamento
              </Button>
            )}
            <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={onDiscard}>
              <Trash2 size={15} /> Não é impedimento
            </Button>
          </>
        )}
        {item.azure_url ? (
          <a
            href={item.azure_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-8 items-center gap-2 rounded-md border border-line bg-white px-3 text-sm font-medium hover:bg-paper"
          >
            Ver no Azure <ExternalLink size={14} />
          </a>
        ) : null}
        {canReplyAzure ? (
          <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={onToggleReply}>
            <MessageSquare size={15} /> {item.azure_replied ? 'Nova devolutiva' : 'Responder no Azure'}
          </Button>
        ) : null}
        <span className="ml-auto flex flex-wrap items-center gap-2">
          <button type="button" className="text-sm text-muted hover:text-ink" onClick={onHistory}>
            Histórico
          </button>
          <Button type="button" variant="secondary" size="sm" onClick={onToggleNote}>
            Registrar observação
          </Button>
        </span>
      </div>
      {noteOpen ? (
        <div className="mt-3 space-y-2">
          <textarea
            className="min-h-20 w-full rounded-md border border-line px-3 py-2 text-sm"
            placeholder="Observação interna. Não é enviada ao Azure DevOps."
            value={note}
            onChange={(event) => onNoteChange(event.target.value)}
          />
          <Button type="button" size="sm" variant="secondary" disabled={busy || !note.trim()} onClick={onSaveNote}>
            Salvar observação
          </Button>
        </div>
      ) : null}
      {replyOpen ? (
        <div className="mt-3 space-y-2 rounded-lg border border-line bg-paper/60 p-3">
          <p className="text-xs text-muted">
            A devolutiva será publicada na discussão do work item #{item.work_item_id}, marcando{' '}
            {item.comment_author || 'o autor do comentário'} no Azure DevOps.
          </p>
          <textarea
            className="min-h-24 w-full rounded-md border border-line bg-white px-3 py-2 text-sm"
            placeholder="Escreva a devolutiva ao autor do impedimento…"
            value={reply}
            onChange={(event) => onReplyChange(event.target.value)}
          />
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" disabled={busy || !reply.trim()} onClick={onSendReply}>
              Publicar resposta no Azure
            </Button>
            <Button type="button" size="sm" variant="secondary" onClick={onToggleReply}>
              Cancelar
            </Button>
          </div>
        </div>
      ) : null}
    </article>
  )
}
