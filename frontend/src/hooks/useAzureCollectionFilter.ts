import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  AZURE_COLLECTION_FILTER_STORAGE,
  AZURE_COLLECTION_FILTER_OPTIONS,
  parseAzureCollectionFilter,
  type AzureCollectionFilterValue,
} from '@/lib/azureCollectionFilter'

const SEARCH_PARAM = 'azure_organization'

export function useAzureCollectionFilter() {
  const [searchParams, setSearchParams] = useSearchParams()
  const fromUrl = searchParams.get(SEARCH_PARAM)

  const initial = useMemo(() => {
    if (fromUrl) return parseAzureCollectionFilter(fromUrl)
    try {
      const stored = localStorage.getItem(AZURE_COLLECTION_FILTER_STORAGE)
      return parseAzureCollectionFilter(stored)
    } catch {
      return 'all' as AzureCollectionFilterValue
    }
  }, [fromUrl])

  const [value, setValueState] = useState<AzureCollectionFilterValue>(initial)

  useEffect(() => {
    setValueState(initial)
  }, [initial])

  const setValue = useCallback(
    (next: AzureCollectionFilterValue) => {
      setValueState(next)
      try {
        localStorage.setItem(AZURE_COLLECTION_FILTER_STORAGE, next)
      } catch {
        /* ignore */
      }
      const params = new URLSearchParams(searchParams)
      if (next === 'all') {
        params.delete(SEARCH_PARAM)
      } else {
        params.set(SEARCH_PARAM, next)
      }
      setSearchParams(params, { replace: true })
    },
    [searchParams, setSearchParams],
  )

  return {
    value,
    setValue,
    options: AZURE_COLLECTION_FILTER_OPTIONS,
  }
}
