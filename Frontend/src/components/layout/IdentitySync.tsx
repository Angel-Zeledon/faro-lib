'use client'

/**
 * Keeps the cached identity (`fp_user`) in step with the server.
 *
 * The stored user is written at login and read synchronously by every screen
 * (`getUser()?.role`) to decide which buttons to show. An analyst demoted to
 * viewer kept seeing "Analista" and "Agregar proveedor" until they logged out
 * (prod QA F47, 2026-11-30) — the server refused the writes, the screen kept
 * offering them. On mount and whenever the tab regains focus this asks
 * /users/me; when the role changed it rewrites the cache and reloads once, so
 * every screen re-reads it. A name change is patched without a reload.
 */
import { useEffect } from 'react'
import { getMe } from '@/lib/api'
import { getUser, patchUser } from '@/lib/auth'

const MIN_GAP_MS = 60_000

export default function IdentitySync() {
  useEffect(() => {
    let last = 0
    let alive = true
    const check = () => {
      const now = Date.now()
      if (now - last < MIN_GAP_MS) return
      last = now
      getMe()
        .then(me => {
          if (!alive) return
          const cached = getUser()
          if (!cached || cached.id !== me.id) return
          if (cached.role !== me.role) {
            patchUser({ role: me.role, full_name: me.full_name })
            window.location.reload()
          } else if (cached.full_name !== me.full_name) {
            patchUser({ full_name: me.full_name })
          }
        })
        .catch(() => { /* an expired session is the auth layer's problem */ })
    }
    check()
    const onFocus = () => { if (document.visibilityState === 'visible') check() }
    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onFocus)
    return () => {
      alive = false
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onFocus)
    }
  }, [])
  return null
}
