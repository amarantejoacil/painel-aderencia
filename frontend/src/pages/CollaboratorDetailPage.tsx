import { useCallback, useEffect, useMemo, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { StatusBadge } from '@/components/StatusBadge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Table, Td, Th } from '@/components/ui/table'
import {
  api,
  type CollaboratorAbsence,
  type CollaboratorAnalysis,
  type CollaboratorSummary,
  type DayResult,
  type DayTask,
} from '@/lib/api'
import {
  ABSENCE_TYPE_LABEL,
  currentYearMonth,
  countWeekdaysBetween,
  countWeekdaysInMonthRange,
  formatDate,
  formatAzureState,
  formatDateRange,
  formatDateWithWeekday,
  formatHours,
  formatPercent,
  dayStatusLabel,
  isWeekendDate,
  monthLabel,
} from '@/lib/format'
import { AzureCollectionFilter } from '@/components/AzureCollectionFilter'
import { useAzureCollectionFilter } from '@/hooks/useAzureCollectionFilter'
import { cn } from '@/lib/utils'

const EMPTY_ABSENCE: {
  type: CollaboratorAbsence['type']
  start_date: string
  end_date: string
  note: string
} = {
  type: 'medical_certificate',
  start_date: '',
  end_date: '',
  note: '',
}

type CollaboratorKpiKey =
  | 'hours_expected'
  | 'hours_executed'
  | 'hours_adherence'
  | 'regular'
  | 'missing'
  | 'incomplete'
  | 'excess'
  | 'pending'
  | 'day_adherence'
  | 'justified_absence'
  | 'not_required'

const KPI_TITLES: Record<CollaboratorKpiKey, string> = {
  hours_expected: 'Horas esperadas — dias com cobrança',
  hours_executed: 'Horas executadas — por dia',
  hours_adherence: 'Aderência de horas — lançamentos do período',
  regular: 'Dias regulares',
  missing: 'Dias sem lançamento',
  incomplete: 'Dias incompletos',
  excess: 'Dias excedentes',
  pending: 'Dias com pendência',
  day_adherence: 'Dias úteis obrigatórios',
  justified_absence: 'Ausências justificadas',
  not_required: 'Dias não exigidos',
}

const PENDING_STATUSES = new Set(['missing', 'incomplete', 'excess'])
const MANDATORY_STATUSES = new Set(['regular', 'incomplete', 'missing', 'excess'])

function daysForKpi(key: CollaboratorKpiKey, days: DayResult[]): DayResult[] {
  const sorted = [...days].sort((a, b) => a.date.localeCompare(b.date))
  switch (key) {
    case 'hours_expected':
    case 'hours_executed':
    case 'hours_adherence':
      return sorted.filter((day) => Number(day.expected) > 0)
    case 'regular':
      return sorted.filter((day) => day.status === 'regular')
    case 'missing':
      return sorted.filter((day) => day.status === 'missing')
    case 'incomplete':
      return sorted.filter((day) => day.status === 'incomplete')
    case 'excess':
      return sorted.filter((day) => day.status === 'excess')
    case 'pending':
      return sorted.filter((day) => PENDING_STATUSES.has(day.status))
    case 'day_adherence':
      return sorted.filter((day) => MANDATORY_STATUSES.has(day.status))
    case 'justified_absence':
      return sorted.filter((day) => day.status === 'justified_absence')
    case 'not_required':
      return sorted.filter((day) => day.status === 'not_required')
    default:
      return []
  }
}

function CollaboratorKpiSection({
  summary,
  onOpenKpi,
}: {
  summary: CollaboratorSummary
  onOpenKpi: (key: CollaboratorKpiKey) => void
}) {
  const mandatoryDays = summary.regular + summary.incomplete + summary.missing + summary.excess
  const pendingDays = summary.missing + summary.incomplete + summary.excess
  const dayAdherence = mandatoryDays > 0 ? (summary.regular / mandatoryDays) * 100 : 100

  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-medium uppercase tracking-wide text-muted">Horas no período</p>
        <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <KpiCard
            title="Esperado"
            value={formatHours(summary.expected)}
            onClick={() => onOpenKpi('hours_expected')}
          />
          <KpiCard
            title="Executado"
            value={formatHours(summary.executed)}
            onClick={() => onOpenKpi('hours_executed')}
          />
          <KpiCard
            title="Aderência de horas"
            value={formatPercent(summary.adherence)}
            accent
            onClick={() => onOpenKpi('hours_adherence')}
          />
        </div>
      </div>

      <div>
        <p className="text-xs font-medium uppercase tracking-wide text-muted">Situação dos dias úteis obrigatórios</p>
        <p className="mt-0.5 text-sm text-muted">
          {mandatoryDays} dia(s) com exigência de lançamento no período. Clique em um indicador para ver os dias.
        </p>
        <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            title="Dias regulares"
            value={String(summary.regular)}
            hint="Carga do dia atendida"
            ok={summary.regular > 0 && pendingDays === 0}
            onClick={() => onOpenKpi('regular')}
          />
          <KpiCard
            title="Sem lançamento"
            value={String(summary.missing)}
            hint="Nenhuma Task na importação"
            warn={summary.missing > 0}
            onClick={() => onOpenKpi('missing')}
          />
          <KpiCard
            title="Incompletos"
            value={String(summary.incomplete)}
            hint="Horas abaixo do esperado"
            warn={summary.incomplete > 0}
            onClick={() => onOpenKpi('incomplete')}
          />
          <KpiCard
            title="Excedentes"
            value={String(summary.excess)}
            hint="Horas acima da carga"
            warn={summary.excess > 0}
            onClick={() => onOpenKpi('excess')}
          />
          <KpiCard
            title="Dias com pendência"
            value={String(pendingDays)}
            hint="Sem lançamento, incompleto ou excedente"
            warn={pendingDays > 0}
            onClick={() => onOpenKpi('pending')}
          />
          <KpiCard
            title="Aderência de dias"
            value={formatPercent(dayAdherence)}
            accent={pendingDays === 0}
            onClick={() => onOpenKpi('day_adherence')}
          />
          <KpiCard
            title="Ausências justificadas"
            value={String(summary.justified_absence)}
            hint="Cadastro de ausência ou calendário"
            onClick={() => onOpenKpi('justified_absence')}
          />
          <KpiCard
            title="Dias não exigidos"
            value={String(summary.not_required)}
            hint="Fim de semana, antes da entrada, feriado, etc."
            muted
            onClick={() => onOpenKpi('not_required')}
          />
        </div>
      </div>
    </div>
  )
}

function KpiCard({
  title,
  value,
  hint,
  accent,
  warn,
  ok,
  muted,
  onClick,
}: {
  title: string
  value: string
  hint?: string
  accent?: boolean
  warn?: boolean
  ok?: boolean
  muted?: boolean
  onClick?: () => void
}) {
  const interactive = Boolean(onClick)
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!onClick) return
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onClick()
    }
  }
  return (
    <Card
      role={interactive ? 'button' : undefined}
      tabIndex={interactive ? 0 : undefined}
      className={cn(
        interactive &&
          'cursor-pointer transition-shadow hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent',
        accent && 'bg-accent-soft',
        warn && 'border-amber-200 bg-amber-50/60',
        ok && 'border-emerald-200 bg-emerald-50/50',
        muted && 'border-line bg-paper',
      )}
      onClick={onClick}
      onKeyDown={handleKeyDown}
    >
      <p className="text-xs uppercase text-muted">{title}</p>
      <p className="mt-1 text-xl font-semibold">{value}</p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </Card>
  )
}

function CollaboratorKpiModal({
  kpi,
  days,
  year,
  month,
  endDate,
  onClose,
  onPickDay,
}: {
  kpi: CollaboratorKpiKey
  days: DayResult[]
  year: number
  month: number
  endDate: string | null | undefined
  onClose: () => void
  onPickDay: (day: DayResult) => void
}) {
  const rows = useMemo(() => daysForKpi(kpi, days), [kpi, days])

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
      role="presentation"
    >
      <Card
        className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden p-0"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <h3 className="text-lg font-semibold">
              {KPI_TITLES[kpi]} — {monthLabel(year, month)}
            </h3>
            <p className="mt-1 text-sm text-muted">
              {rows.length} registro{rows.length === 1 ? '' : 's'}. Clique em uma linha para ver as Tasks no painel.
            </p>
          </div>
          <Button type="button" size="sm" variant="ghost" onClick={onClose}>
            Fechar
          </Button>
        </div>
        <div className="overflow-auto px-5 py-4">
          {rows.length === 0 ? (
            <p className="text-sm text-muted">Nenhum registro neste indicador para o período.</p>
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Data</Th>
                  <Th className="text-right">Esperado</Th>
                  <Th className="text-right">Executado</Th>
                  <Th className="text-right">Diferença</Th>
                  <Th>Situação</Th>
                  <Th>Tasks</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((day) => (
                  <tr
                    key={day.date}
                    className="cursor-pointer hover:bg-paper/80"
                    onClick={() => {
                      onPickDay(day)
                      onClose()
                    }}
                  >
                    <Td className="font-medium">{formatDateWithWeekday(day.date)}</Td>
                    <Td className="text-right">{formatHours(day.expected)}</Td>
                    <Td className="text-right">{formatHours(day.executed)}</Td>
                    <Td className="text-right">
                      {Number(day.difference) > 0 ? '+' : ''}
                      {formatHours(day.difference)}
                    </Td>
                    <Td>
                      <StatusBadge
                        status={day.status}
                        absenceType={day.absence_type}
                        dayDate={day.date}
                        endDate={endDate}
                      />
                    </Td>
                    <Td className="text-sm text-muted">
                      {day.task_count > 0
                        ? `${day.task_count} · ${formatDayTaskStatuses(day.tasks)}`
                        : dayStatusLabel(day.status, day.absence_type)}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </div>
      </Card>
    </div>
  )
}

function formatDayTaskStatuses(tasks: DayTask[]): string {
  if (tasks.length === 0) return '—'
  const labels = [
    ...new Set(
      tasks
        .map((task) => task.state)
        .filter((state): state is string => Boolean(state?.trim()))
        .map((state) => formatAzureState(state)),
    ),
  ]
  return labels.length > 0 ? labels.join(', ') : '—'
}

export function CollaboratorDetailPage() {
  const { value: azureOrganization } = useAzureCollectionFilter()
  const { id } = useParams()
  const [params, setSearchParams] = useSearchParams()
  const defaultPeriod = currentYearMonth()
  const year = Number(params.get('year') ?? defaultPeriod.year)
  const month = Number(params.get('month') ?? defaultPeriod.month)
  const collaboratorId = Number(id)
  const [data, setData] = useState<CollaboratorAnalysis | null>(null)
  const [kpiModal, setKpiModal] = useState<CollaboratorKpiKey | null>(null)
  const [absences, setAbsences] = useState<CollaboratorAbsence[]>([])
  const [form, setForm] = useState(EMPTY_ABSENCE)
  const [singleDayAbsence, setSingleDayAbsence] = useState(false)
  const [medicalCoverage, setMedicalCoverage] = useState<
    'full' | 'half_afternoon' | 'half_morning' | 'custom'
  >('full')
  const [customExcusedHours, setCustomExcusedHours] = useState('')
  const [selected, setSelected] = useState<DayResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [absenceError, setAbsenceError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const months = useMemo(
    () =>
      Array.from({ length: 12 }, (_, index) => ({
        value: index + 1,
        label: new Date(2000, index, 1).toLocaleDateString('pt-BR', { month: 'long' }),
      })),
    [],
  )

  const yearOptions = useMemo(() => {
    const center = defaultPeriod.year
    return [center - 1, center, center + 1]
  }, [defaultPeriod.year])

  useEffect(() => {
    if (!params.get('year') || !params.get('month')) {
      const next = new URLSearchParams(params)
      next.set('year', String(defaultPeriod.year))
      next.set('month', String(defaultPeriod.month))
      setSearchParams(next, { replace: true })
    }
  }, [defaultPeriod.month, defaultPeriod.year, params, setSearchParams])

  const updatePeriod = (nextYear: number, nextMonth: number) => {
    const next = new URLSearchParams(params)
    next.set('year', String(nextYear))
    next.set('month', String(nextMonth))
    setSearchParams(next, { replace: true })
  }

  const load = useCallback(() => {
    if (!id) return
    setLoading(true)
    setError(null)
    Promise.all([
      api.analysis(collaboratorId, year, month, azureOrganization),
      api.listAbsences(collaboratorId),
    ])
      .then(([result, absenceRows]) => {
        setData(result)
        setAbsences(absenceRows)
        setSelected(null)
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }, [collaboratorId, id, month, year, azureOrganization])

  useEffect(load, [load])

  const isMedicalCertificate = form.type === 'medical_certificate'
  const periodEnd = singleDayAbsence ? form.start_date : form.end_date
  const dailyHours = data ? Number(data.summary.collaborator.daily_hours) : 8
  const isSingleCalendarDay =
    Boolean(form.start_date) && Boolean(periodEnd) && form.start_date === periodEnd
  const canUsePartialAbsence = isMedicalCertificate && (singleDayAbsence || isSingleCalendarDay)

  const resolvedExcusedHours = useMemo(() => {
    if (!canUsePartialAbsence || medicalCoverage === 'full') return null
    if (medicalCoverage === 'half_afternoon' || medicalCoverage === 'half_morning') {
      return dailyHours / 2
    }
    const parsed = Number(customExcusedHours)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null
  }, [canUsePartialAbsence, medicalCoverage, customExcusedHours, dailyHours])

  const absencePreview = useMemo(() => {
    if (!form.start_date || !periodEnd) return null
    if (periodEnd < form.start_date) {
      return { error: 'A data final deve ser igual ou posterior à data inicial.' }
    }
    const totalWeekdays = countWeekdaysBetween(form.start_date, periodEnd)
    const inMonthWeekdays = countWeekdaysInMonthRange(form.start_date, periodEnd, year, month)
    const partial =
      resolvedExcusedHours != null && resolvedExcusedHours > 0 && resolvedExcusedHours < dailyHours
    return {
      rangeLabel: formatDateRange(form.start_date, periodEnd),
      totalWeekdays,
      inMonthWeekdays,
      partial,
      excusedHours: resolvedExcusedHours,
      expectedAfter: partial ? Math.max(0, dailyHours - resolvedExcusedHours) : null,
    }
  }, [form.start_date, periodEnd, year, month, resolvedExcusedHours, dailyHours])

  const submitAbsence = async (event: FormEvent) => {
    event.preventDefault()
    setAbsenceError(null)
    if (!form.start_date) {
      setAbsenceError('Informe a data inicial.')
      return
    }
    if (!singleDayAbsence && !form.end_date) {
      setAbsenceError(
        isMedicalCertificate
          ? 'Informe a data final do período do atestado.'
          : 'Informe a data final do período ou marque “Um único dia”.',
      )
      return
    }
    const endDate = singleDayAbsence ? form.start_date : form.end_date
    if (endDate < form.start_date) {
      setAbsenceError('A data final deve ser igual ou posterior à data inicial.')
      return
    }
    if (
      isMedicalCertificate &&
      medicalCoverage !== 'full' &&
      form.start_date !== endDate
    ) {
      setAbsenceError(
        'Meio período só vale para um único dia. Marque “Um único dia” ou cadastre dia inteiro no período.',
      )
      return
    }
    let excused_hours: number | null = null
    if (isMedicalCertificate && form.start_date === endDate && medicalCoverage !== 'full') {
      if (medicalCoverage === 'custom') {
        excused_hours = Number(customExcusedHours)
        if (!Number.isFinite(excused_hours) || excused_hours <= 0) {
          setAbsenceError('Informe as horas abonadas.')
          return
        }
      } else {
        excused_hours = dailyHours / 2
      }
      if (excused_hours >= dailyHours) {
        setAbsenceError(
          `As horas abonadas devem ser menores que a carga diária (${formatHours(dailyHours)}).`,
        )
        return
      }
    }
    try {
      await api.createAbsence(collaboratorId, {
        type: form.type,
        start_date: form.start_date,
        end_date: endDate,
        note: form.note.trim() || null,
        excused_hours,
      })
      setForm(EMPTY_ABSENCE)
      setSingleDayAbsence(false)
      setMedicalCoverage('full')
      setCustomExcusedHours('')
      load()
    } catch (err) {
      setAbsenceError((err as Error).message)
    }
  }

  if (loading) return <Card className="text-muted">Carregando detalhe do colaborador…</Card>
  if (error) return <Card className="border-red-200 bg-red-50 text-red-800">{error}</Card>
  if (!data) return null

  const { summary } = data

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
        <Link to={`/?year=${year}&month=${month}`} className="text-sm text-accent hover:underline">
          ← Voltar ao dashboard
        </Link>
        <h2 className="mt-2 text-2xl font-semibold">{summary.collaborator.name}</h2>
        <p className="text-sm text-muted">
          {monthLabel(year, month)} · Azure: {summary.collaborator.azure_name} · carga{' '}
          {formatHours(summary.collaborator.daily_hours)}
          {summary.collaborator.end_date && (
            <>
              {' '}
              · Desligamento: {formatDate(summary.collaborator.end_date)}
              {!summary.collaborator.active ? ' (inativo)' : ''}
            </>
          )}
        </p>
        {summary.collaborator.end_date && (
          <p className="mt-2 text-sm text-slate-700">
            A partir de {formatDate(summary.collaborator.end_date)} não são exigidos lançamentos do Azure para este
            colaborador.
          </p>
        )}
        </div>
        <div className="flex w-full max-w-md flex-col gap-3 sm:items-stretch">
          <AzureCollectionFilter className="text-sm" />
          <div className="grid grid-cols-2 gap-3">
            <label className="text-sm">
              <span className="mb-1 block text-muted">Mês</span>
              <select
                className="h-10 w-full rounded-md border border-line bg-white px-3"
                value={month}
                onChange={(event) => updatePeriod(year, Number(event.target.value))}
              >
                {months.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-muted">Ano</span>
              <select
                className="h-10 w-full rounded-md border border-line bg-white px-3"
                value={year}
                onChange={(event) => updatePeriod(Number(event.target.value), month)}
              >
                {yearOptions.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      </div>

      {kpiModal && (
        <CollaboratorKpiModal
          kpi={kpiModal}
          days={data.days}
          year={year}
          month={month}
          endDate={summary.collaborator.end_date}
          onClose={() => setKpiModal(null)}
          onPickDay={setSelected}
        />
      )}

      <CollaboratorKpiSection summary={summary} onOpenKpi={setKpiModal} />

      <Card>
        <h3 className="text-lg font-semibold">Ausências / Exceções</h3>
        <p className="mt-1 text-sm text-muted">
          Registre ausências individuais do colaborador. Cada registro vale para{' '}
          <span className="font-medium">todo o período</span> (início e fim inclusivos). Esses dias
          não exigem lançamento no Azure e deixam de contar como inconsistência.
        </p>
        {isMedicalCertificate && (
          <p className="mt-2 rounded-md border border-blue-200 bg-blue-50/80 px-3 py-2 text-sm text-blue-950">
            <span className="font-medium">Atestado médico:</span> use período para vários dias inteiros
            ou <span className="font-medium">um único dia</span> com meio período (ex.: tarde abonada).
            No meio período, abona-se parte da carga ({formatHours(dailyHours)}) e o restante continua
            exigindo lançamento no Azure.
          </p>
        )}
        <form className="mt-4 space-y-4" onSubmit={submitAbsence}>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
            <div>
              <Label htmlFor="absence-type">Tipo</Label>
              <select
                id="absence-type"
                className="h-10 w-full rounded-md border border-line bg-white px-3 text-sm"
                value={form.type}
                onChange={(event) => {
                  const type = event.target.value as CollaboratorAbsence['type']
                  setForm({ ...form, type })
                  if (type === 'medical_certificate') {
                    setSingleDayAbsence(false)
                  }
                }}
                required
              >
                {Object.entries(ABSENCE_TYPE_LABEL).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end pb-1 md:col-span-2 lg:col-span-3">
              <label className="flex cursor-pointer items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={singleDayAbsence}
                  onChange={(event) => {
                    setSingleDayAbsence(event.target.checked)
                    if (event.target.checked) {
                      setForm((current) => ({ ...current, end_date: '' }))
                    }
                  }}
                />
                Um único dia (início e fim iguais)
              </label>
            </div>
            {canUsePartialAbsence && (
              <>
                <div className="md:col-span-2">
                  <Label htmlFor="medical-coverage">Abrangência (atestado em um dia)</Label>
                  <select
                    id="medical-coverage"
                    className="h-10 w-full rounded-md border border-line bg-white px-3 text-sm"
                    value={medicalCoverage}
                    onChange={(event) =>
                      setMedicalCoverage(
                        event.target.value as 'full' | 'half_afternoon' | 'half_morning' | 'custom',
                      )
                    }
                  >
                    <option value="full">Dia inteiro abonado</option>
                    <option value="half_afternoon">Meio período — tarde abonada</option>
                    <option value="half_morning">Meio período — manhã abonada</option>
                    <option value="custom">Outras horas abonadas</option>
                  </select>
                </div>
                {medicalCoverage === 'custom' && (
                  <div>
                    <Label htmlFor="excused-hours">Horas abonadas</Label>
                    <Input
                      id="excused-hours"
                      type="number"
                      min={0.5}
                      max={dailyHours}
                      step="any"
                      inputMode="decimal"
                      value={customExcusedHours}
                      onChange={(event) => setCustomExcusedHours(event.target.value)}
                      placeholder={`Menor que ${formatHours(dailyHours)}`}
                      required
                    />
                  </div>
                )}
              </>
            )}
            {isMedicalCertificate && !canUsePartialAbsence && (
              <p className="text-xs text-muted md:col-span-2 lg:col-span-4">
                Para atestado de meio período, marque &quot;Um único dia&quot; ou use a mesma data no
                início e no fim.
              </p>
            )}
            <div>
              <Label htmlFor="absence-start">
                {singleDayAbsence ? 'Data' : isMedicalCertificate ? 'Início do atestado' : 'Data inicial'}
              </Label>
              <Input
                id="absence-start"
                type="date"
                value={form.start_date}
                onChange={(event) => setForm({ ...form, start_date: event.target.value })}
                required
              />
            </div>
            {!singleDayAbsence && (
              <div>
                <Label htmlFor="absence-end">
                  {isMedicalCertificate ? 'Fim do atestado' : 'Data final'}
                </Label>
                <Input
                  id="absence-end"
                  type="date"
                  value={form.end_date}
                  min={form.start_date || undefined}
                  onChange={(event) => setForm({ ...form, end_date: event.target.value })}
                  required
                />
              </div>
            )}
            <div className={singleDayAbsence ? 'md:col-span-2' : ''}>
              <Label htmlFor="absence-note">Observação</Label>
              <Input
                id="absence-note"
                value={form.note}
                onChange={(event) => setForm({ ...form, note: event.target.value })}
                placeholder={isMedicalCertificate ? 'Ex.: CID, número do atestado' : 'Opcional'}
              />
            </div>
          </div>

          {absencePreview && (
            <div
              className={cn(
                'rounded-md border px-3 py-2 text-sm',
                'error' in absencePreview
                  ? 'border-red-200 bg-red-50 text-red-800'
                  : 'border-line bg-paper text-ink',
              )}
            >
              {'error' in absencePreview ? (
                absencePreview.error
              ) : (
                <>
                  <p>
                    <span className="text-muted">Período: </span>
                    <span className="font-medium">{absencePreview.rangeLabel}</span>
                  </p>
                  <p className="mt-1 text-muted">
                    {absencePreview.partial ? (
                      <>
                        Meio período: {formatHours(absencePreview.excusedHours ?? 0)} abonadas ·
                        permanecem {formatHours(absencePreview.expectedAfter ?? 0)} exigidas no dia
                        (lançamento no Azure).
                      </>
                    ) : (
                      <>
                        {absencePreview.totalWeekdays} dia(s) útil(is) no intervalo
                        {absencePreview.inMonthWeekdays !== absencePreview.totalWeekdays && (
                          <>
                            {' '}
                            · {absencePreview.inMonthWeekdays} dia(s) útil(is) em{' '}
                            {monthLabel(year, month)}
                          </>
                        )}
                        . Serão marcados como ausência justificada (dia inteiro).
                      </>
                    )}
                  </p>
                </>
              )}
            </div>
          )}

          <div>
            <Button type="submit">
              {isMedicalCertificate && !singleDayAbsence
                ? 'Cadastrar atestado do período'
                : 'Cadastrar ausência'}
            </Button>
          </div>
        </form>
        {absenceError && <p className="mt-3 text-sm text-red-700">{absenceError}</p>}

        {absences.length > 0 && (
          <div className="mt-4 overflow-x-auto">
            <Table>
              <thead>
                <tr>
                  <Th>Tipo</Th>
                  <Th>Período</Th>
                  <Th>Observação</Th>
                  <Th />
                </tr>
              </thead>
              <tbody>
                {absences.map((row) => (
                  <tr key={row.id}>
                    <Td>{ABSENCE_TYPE_LABEL[row.type]}</Td>
                    <Td>
                      {row.start_date === row.end_date
                        ? formatDate(row.start_date)
                        : formatDateRange(row.start_date, row.end_date)}
                      <span className="ml-2 text-xs text-muted">
                        ({countWeekdaysBetween(row.start_date, row.end_date)} dia(s) útil(is)
                        {row.excused_hours != null && Number(row.excused_hours) > 0
                          ? ` · ${formatHours(row.excused_hours)} abonadas/dia`
                          : ''}
                        )
                      </span>
                    </Td>
                    <Td>{row.note || '—'}</Td>
                    <Td className="text-right">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={async () => {
                          await api.deleteAbsence(collaboratorId, row.id)
                          load()
                        }}
                      >
                        Remover
                      </Button>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-[1.3fr_0.9fr]">
        <Card className="p-0">
          <Table>
            <thead>
              <tr>
                <Th>Data</Th>
                <Th className="text-right">Esperado</Th>
                <Th className="text-right">Executado</Th>
                <Th className="text-right">Diferença</Th>
                <Th>Status da Task</Th>
                <Th>Situação</Th>
              </tr>
            </thead>
            <tbody>
              {data.days.map((day) => {
                const weekend = isWeekendDate(day.date)
                const absence = day.status === 'justified_absence'
                const partialAbsence =
                  Boolean(day.absence_excused_hours) &&
                  Number(day.absence_excused_hours) > 0 &&
                  day.status !== 'justified_absence'
                return (
                  <tr
                    key={day.date}
                    className={cn(
                      'cursor-pointer',
                      absence && 'bg-blue-50 hover:bg-blue-100',
                      partialAbsence && 'bg-sky-50 hover:bg-sky-100',
                      !absence && !partialAbsence && weekend && 'bg-red-50 hover:bg-red-100',
                      !absence && !partialAbsence && !weekend && 'hover:bg-paper/80',
                      selected?.date === day.date &&
                        (absence
                          ? 'bg-blue-100 ring-2 ring-inset ring-blue-200'
                          : partialAbsence
                            ? 'bg-sky-100 ring-2 ring-inset ring-sky-200'
                            : weekend
                              ? 'bg-red-100 ring-2 ring-inset ring-red-200'
                              : 'bg-accent-soft'),
                    )}
                    onClick={() => setSelected(day)}
                  >
                    <Td className={cn('font-medium', absence && 'text-blue-800', weekend && !absence && 'text-red-700')}>
                      {formatDateWithWeekday(day.date)}
                    </Td>
                    <Td className="text-right">{formatHours(day.expected)}</Td>
                    <Td className="text-right">{formatHours(day.executed)}</Td>
                    <Td className="text-right">
                      {Number(day.difference) > 0 ? '+' : ''}
                      {formatHours(day.difference)}
                    </Td>
                    <Td className="text-sm">{formatDayTaskStatuses(day.tasks)}</Td>
                    <Td>
                      <StatusBadge
                        status={day.status}
                        absenceType={day.absence_type}
                        dayDate={day.date}
                        endDate={summary.collaborator.end_date}
                      />
                    </Td>
                  </tr>
                )
              })}
            </tbody>
          </Table>
        </Card>

        <Card>
          {!selected && (
            <p className="text-sm text-muted">Clique em um dia para ver as Tasks que compõem o lançamento.</p>
          )}
          {selected && (
            <div className="space-y-3">
              <div>
                <h3 className="text-lg font-semibold">
                  {formatDateWithWeekday(selected.date)} — {formatHours(selected.executed)}
                </h3>
                {selected.status === 'justified_absence' && selected.absence_type && (
                  <p className="text-sm text-blue-800">
                    Motivo: {ABSENCE_TYPE_LABEL[selected.absence_type] ?? selected.absence_type}
                    {selected.absence_note ? ` · ${selected.absence_note}` : ''}
                  </p>
                )}
                {selected.absence_excused_hours &&
                  Number(selected.absence_excused_hours) > 0 &&
                  selected.status !== 'justified_absence' && (
                    <p className="text-sm text-sky-900">
                      Atestado parcial: {formatHours(selected.absence_excused_hours)} abonadas ·
                      esperado no dia {formatHours(selected.expected)} (carga{' '}
                      {formatHours(summary.collaborator.daily_hours)}).
                      {selected.absence_note ? ` · ${selected.absence_note}` : ''}
                    </p>
                  )}
                {isWeekendDate(selected.date) && selected.status !== 'justified_absence' && (
                  <p className="text-sm text-red-700">Fim de semana — não exige lançamento de Tasks.</p>
                )}
                {summary.collaborator.end_date &&
                  selected.date >= summary.collaborator.end_date &&
                  selected.status === 'not_required' &&
                  !isWeekendDate(selected.date) && (
                    <p className="text-sm text-slate-700">
                      Colaborador desligado — lançamentos do Azure não são exigidos a partir de{' '}
                      {formatDate(summary.collaborator.end_date)}.
                    </p>
                  )}
                {selected.status === 'justified_absence' ? (
                  <p className="text-sm text-muted">Ausência justificada — não exige lançamento de Tasks.</p>
                ) : selected.status === 'missing' && selected.task_count === 0 ? (
                  <p className="text-sm font-medium text-red-800">
                    Não existe lançamento para este dia na importação do Azure Boards.
                  </p>
                ) : (
                  <p className="text-sm text-muted">
                    {selected.task_count === 0
                      ? 'Nenhuma Task lançada neste dia.'
                      : selected.hours_source === 'presence'
                        ? 'O CSV não trouxe horas. O dia foi considerado pela presença de Task.'
                        : `Soma das horas executadas das ${selected.task_count} Task(s).`}
                  </p>
                )}
              </div>
              {selected.tasks.length === 0 ? (
                <p className="text-sm text-muted">Sem atividades.</p>
              ) : (
                <ul className="space-y-2">
                  {selected.tasks.map((task) => (
                    <li key={task.task_id} className="rounded-md border border-line p-3">
                      <p className="font-medium">
                        Task {task.task_id} — {task.title}
                      </p>
                      <dl className="mt-2 space-y-1 text-sm">
                        {task.activity_category && (
                          <div className="flex flex-wrap gap-1">
                            <dt className="font-medium text-muted">Atividade:</dt>
                            <dd>{task.activity_category}</dd>
                          </div>
                        )}
                        <div className="flex flex-wrap gap-1">
                          <dt className="font-medium text-muted">Horas executadas:</dt>
                          <dd>
                            {task.completed_hours != null
                              ? formatHours(task.completed_hours)
                              : 'Não informadas'}
                          </dd>
                        </div>
                        <div className="flex flex-wrap gap-1">
                          <dt className="font-medium text-muted">Status da Task:</dt>
                          <dd className="font-medium text-ink">
                            {task.state ? formatAzureState(task.state) : '—'}
                          </dd>
                        </div>
                      </dl>
                    </li>
                  ))}
                </ul>
              )}
              {selected.tasks.length > 0 && selected.status !== 'justified_absence' && (
                <p className="text-sm font-medium">Total: {formatHours(selected.executed)}</p>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
