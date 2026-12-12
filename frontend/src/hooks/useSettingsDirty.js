import { createContext, useContext, useEffect } from 'react'

// Batch E: Studio -> Settings is one page of independently saved sections.
// Each section reports whether it holds unsaved edits so the page can warn
// before a tab switch, an in-app link, a refresh or closing the tab would
// drop them. Nothing is written to browser storage: Settings can include
// payment and integration configuration, so there is deliberately no
// draft copy or automatic restore here.
export const SettingsDirtyContext = createContext(null)

export function sameSettings(a, b) {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
}

export function useReportSettingsDirty(key, dirty) {
  const report = useContext(SettingsDirtyContext)
  useEffect(() => {
    if (!report) return undefined
    report(key, !!dirty)
    return () => report(key, false)
  }, [report, key, dirty])
}
