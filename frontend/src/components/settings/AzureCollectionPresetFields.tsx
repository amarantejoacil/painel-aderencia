import { Label } from '@/components/ui/label'
import {
  findPresetById,
  presetIdForDraft,
  TJMT_AZURE_COLLECTION_PRESETS,
  type AzureCollectionPreset,
} from '@/lib/azureDevOpsCollectionPresets'
import { cn } from '@/lib/utils'

type Props = {
  baseUrl: string
  organization: string
  onChange: (next: { base_url: string; organization: string }) => void
  className?: string
}

const selectClass =
  'mt-1 w-full rounded-md border border-line bg-paper px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/30'

/** Usado apenas ao cadastrar uma coleção genérica (fora das abas NIA Hub / DAPI). */
export function AzureCollectionPresetFields({ baseUrl, organization, onChange, className }: Props) {
  const presetId = presetIdForDraft(baseUrl, organization)

  const applyPreset = (id: string) => {
    if (!id) return
    const preset = findPresetById(id)
    if (!preset) return
    onChange({ base_url: preset.base_url, organization: preset.organization })
  }

  return (
    <div className={cn('space-y-2', className)}>
      <Label htmlFor="azure-preset-collection">Departamento / coleção TJMT</Label>
      <select
        id="azure-preset-collection"
        className={selectClass}
        value={presetId}
        onChange={(e) => applyPreset(e.target.value)}
      >
        <option value="">Selecione…</option>
        {TJMT_AZURE_COLLECTION_PRESETS.map((preset) => (
          <option key={preset.id} value={preset.id}>
            {preset.department} ({preset.organization}) — {preset.collection_url}
          </option>
        ))}
      </select>
    </div>
  )
}

export function DepartmentIdentityBanner({ preset }: { preset: AzureCollectionPreset }) {
  const accent =
    preset.id === 'dapi'
      ? 'border-l-sky-600 bg-sky-50/80'
      : 'border-l-emerald-600 bg-emerald-50/80'

  return (
    <div className={cn('rounded-md border border-line border-l-4 px-4 py-3', accent)}>
      <p className="text-xs font-semibold uppercase tracking-[0.12em] text-muted">{preset.department}</p>
      <p className="mt-0.5 text-sm font-semibold text-ink">
        Azure DevOps · {preset.organization}
      </p>
      <p className="mt-1 text-xs text-muted">{preset.description}</p>
      <p className="mt-2 font-mono text-xs text-ink/80">{preset.collection_url}</p>
    </div>
  )
}
