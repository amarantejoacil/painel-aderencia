import type { SprintAnalysis } from '@/lib/api'
import type { SprintAnalysisRiskItem } from '@/lib/sprintAnalysisResult'
import { formatDateTime } from '@/lib/format'
import { cn } from '@/lib/utils'

export type ExplicitImpediment = NonNullable<
  NonNullable<SprintAnalysis['pack']>['explicit_impediments']
>[number]

const RESOLUTION_LABEL: Record<string, string> = {
  active: 'Impedimento em aberto (conforme registros)',
  resolved: 'Impedimento com evidência de resolução',
  unknown: 'Situação atual não confirmada nos comentários',
}

function matchAiInsight(
  workItemId: number,
  items: SprintAnalysisRiskItem[],
): SprintAnalysisRiskItem | undefined {
  return items.find((item) => item.evidence_ids.includes(workItemId))
}

function statusBadge(status: string | undefined) {
  if (status === 'resolved') {
    return (
      <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-800">
        Resolvido
      </span>
    )
  }
  return (
    <span className="rounded bg-red-600 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-white">
      Impedimento registrado
    </span>
  )
}

export function ConfirmedImpediments({
  explicit,
  aiItems,
  emptyNote,
}: {
  explicit: ExplicitImpediment[]
  aiItems: SprintAnalysisRiskItem[]
  emptyNote?: string | null
}) {
  if (explicit.length === 0) {
    return emptyNote ? <p className="mt-2 text-sm text-muted">{emptyNote}</p> : null
  }

  return (
    <ul className="mt-3 space-y-4">
      {explicit.map((item) => {
        const ai = matchAiInsight(item.work_item_id, aiItems)
        const evidences = item.evidences ?? []
        const sprintNames = item.sprint_names?.length
          ? item.sprint_names.join(' · ')
          : item.sprint_name ?? null

        return (
          <li
            key={item.work_item_id}
            className="overflow-hidden rounded-lg border border-red-200 bg-white text-sm shadow-sm"
          >
            <div className="flex flex-wrap items-center gap-2 border-b border-red-100 bg-red-50/60 px-4 py-2">
              {statusBadge(item.resolution_status)}
              {sprintNames ? (
                <span className="text-xs text-muted">Sprint: {sprintNames}</span>
              ) : null}
            </div>

            <div className="space-y-3 px-4 py-3">
              <div>
                <a
                  href={item.azure_url}
                  target="_blank"
                  rel="noreferrer"
                  className="font-semibold text-accent hover:underline"
                >
                  #{item.work_item_id}
                </a>
                {item.title ? <span className="text-ink"> — {item.title}</span> : null}
              </div>

              {evidences.length > 0 ? (
                <div className="space-y-3">
                  {evidences.map((evidence, index) => (
                    <div key={`${evidence.created_at}-${index}`} className="space-y-1">
                      <p className="text-xs text-muted">
                        <span className="font-medium text-ink">
                          {evidence.author ?? 'Autor não identificado'}
                        </span>
                        {evidence.created_at ? (
                          <>
                            {' '}
                            · {formatDateTime(evidence.created_at)}
                          </>
                        ) : null}
                        {evidence.work_item_kind === 'task' ? (
                          <>
                            {' '}
                            · Task{' '}
                            {evidence.azure_url ? (
                              <a
                                href={evidence.azure_url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-accent hover:underline"
                              >
                                #{evidence.work_item_id}
                              </a>
                            ) : (
                              `#${evidence.work_item_id}`
                            )}
                          </>
                        ) : null}
                      </p>
                      <div className="rounded-md border border-red-100 bg-red-50 px-3 py-2 text-sm leading-relaxed text-red-950">
                        {evidence.text}
                      </div>
                    </div>
                  ))}
                </div>
              ) : item.detail_note ? (
                <p className="rounded-md border border-red-100 bg-red-50 px-3 py-2 text-sm text-red-950">
                  {item.detail_note}
                </p>
              ) : null}

              {item.resolution_status === 'resolved' && item.resolution_summary ? (
                <p className="text-xs text-muted">
                  <span className="font-medium text-foreground">Resolução registrada:</span>{' '}
                  {item.resolution_summary}
                </p>
              ) : null}

              <hr className="border-line" />

              <p className="text-muted">
                <span className="font-medium text-foreground">Impacto (IA):</span>{' '}
                {ai?.impact ?? 'Impacto não detalhado nos registros.'}
              </p>
              <p className="text-muted">
                <span className="font-medium text-foreground">Situação:</span>{' '}
                {ai?.known_status ?? RESOLUTION_LABEL[item.resolution_status ?? 'unknown']}
              </p>
              {ai?.recommended_action ? (
                <p className="text-muted">
                  <span className="font-medium text-foreground">Ação sugerida (IA):</span>{' '}
                  {ai.recommended_action}
                </p>
              ) : null}

              <a
                href={item.azure_url}
                target="_blank"
                rel="noreferrer"
                className={cn('inline-block text-sm font-medium text-accent hover:underline')}
              >
                Abrir história no Azure DevOps →
              </a>
            </div>
          </li>
        )
      })}
    </ul>
  )
}