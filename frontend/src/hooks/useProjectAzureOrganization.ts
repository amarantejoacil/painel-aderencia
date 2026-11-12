import { useAzureCollectionFilter } from '@/hooks/useAzureCollectionFilter'
import { TJMT_AZURE_COLLECTION_PRESETS } from '@/lib/azureDevOpsCollectionPresets'
import type { AzureCollectionFilterValue } from '@/lib/azureCollectionFilter'

const DEFAULT_ORG = TJMT_AZURE_COLLECTION_PRESETS[0]?.organization ?? 'NucleoIA'

export function resolveProjectOrganization(filter: AzureCollectionFilterValue): string {
  return filter === 'all' ? DEFAULT_ORG : filter
}

/** Coleção Azure usada nas APIs de /projects (sem opção “Todas”). */
export function useProjectAzureOrganization() {
  const { value, setValue, options } = useAzureCollectionFilter()
  const organization = resolveProjectOrganization(value)
  return { organization, collectionFilter: value, setCollectionFilter: setValue, options }
}
