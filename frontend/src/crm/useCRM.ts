import { useEffect, useRef, useState } from 'react'
import { createCRMEntry } from './types'
import type { CRMEntry, CRMRecords } from './types'
import type { AuthSession } from '../api/auth'
import { fetchCRM, saveCRM } from '../api/crm'
import { loadCRMRecords, saveCRMRecords } from './storage'

export function useCRM(session: AuthSession | null) {
  const email = session?.authenticated ? session.email : null

  const [records, setRecords] = useState<CRMRecords>(
    () => session && !email ? loadCRMRecords() : {}
  )
  const [storageError, setStorageError] = useState(false)
  const [ready, setReady] = useState(!!session && !email)
  const recordsRef = useRef(records)
  const saveQueue = useRef(Promise.resolve())

  useEffect(() => {
    if (!email) return

    let active = true

    fetchCRM(email)
      .then(({ exists, records: saved }) => {
        if (!active) return

        let next = saved

        if (!exists) {
          const local = loadCRMRecords()

          if (
            Object.keys(local).length > 0 &&
            window.confirm(
              'Import CRM information saved in this browser into your account?'
            )
          ) {
            next = local
            saveQueue.current = saveCRM(next, email)
              .catch(() => {
                if (active) setStorageError(true)
              })
          }
        }

        recordsRef.current = next
        setRecords(next)
        setReady(true)
      })
      .catch(() => {
        if (active) setStorageError(true)
      })

    return () => { active = false }
  }, [email])

  function getEntry(supervisorId: number): CRMEntry {
    return { ...createCRMEntry(), ...records[String(supervisorId)] }
  }

  function updateEntry(
    supervisorId: number,
    changes: Partial<Omit<CRMEntry, 'updatedAt'>>,
  ) {
    if (!ready) return

    const key = String(supervisorId)
    const previous = recordsRef.current

    const nextRecords = {
      ...previous,
      [key]: {
        ...previous[key],
        ...changes,
        updatedAt: new Date().toISOString(),
      },
    }

    recordsRef.current = nextRecords
    setRecords(nextRecords)

    if (email) {
      saveQueue.current = saveQueue.current
        .then(() => saveCRM(nextRecords, email))
        .then(() => setStorageError(false))
        .catch(() => setStorageError(true))
    } else {
      setStorageError(!saveCRMRecords(nextRecords))
    }
  }

  return {
    records,
    getEntry,
    updateEntry,
    storageError,
    ready,
  }
}
