import { useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { fetchAdminSettings, saveAdminSettings } from '../api/admin'
import { sameSettings, useReportSettingsDirty } from './useSettingsDirty'

// Loads one Studio settings section (GET /admin/settings) and saves it back
// (PUT /admin/settings with only that key).
export default function useSettingsSection(key) {
  const [value, setValue] = useState(null)
  const [saved, setSaved] = useState(null)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    let active = true
    fetchAdminSettings()
      .then((data) => {
        if (!active) return
        setValue(data[key] || {})
        setSaved(data[key] || {})
      })
      .catch(() => active && setError('Could not load these settings. Please try again.'))
    return () => {
      active = false
    }
  }, [key])
  async function save(next) {
    setSaving(true)
    try {
      const data = await saveAdminSettings({ [key]: next })
      setValue(data?.[key] || next)
      setSaved(data?.[key] || next)
      toast.success('Saved. Public pages use it from their next load.')
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || err?.apiError?.message || 'Could not save. Please check the values.')
    } finally {
      setSaving(false)
    }
  }
  const dirty = value !== null && saved !== null && !sameSettings(value, saved)
  useReportSettingsDirty(key, dirty)
  return { value, setValue, error, saving, save, dirty }
}
