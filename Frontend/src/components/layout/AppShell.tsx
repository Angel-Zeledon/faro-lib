'use client'
import { useEffect } from 'react'
import { usePathname } from 'next/navigation'
import { getTenantCurrency } from '@/lib/api'
import { setActiveCurrency } from '@/lib/currency'
import Sidebar from './Sidebar'
import TopBar from './TopBar'
import SectionTabs, { SECTION_TABS_HEIGHT, useSectionTabs } from './SectionTabs'
import AuthGuard from './AuthGuard'
import SkuSearchOverlay from './SkuSearchOverlay'
import { SidebarProvider } from '@/contexts/SidebarContext'
import { ToastProvider } from '@/contexts/ToastContext'
import { SkuSearchProvider } from '@/contexts/SkuSearchContext'
import { ConfirmProvider } from '@/components/ui/ConfirmDialog'
import { WarehousesProvider } from '@/components/inventory/WarehouseControls'
import { PlanningProvider } from '@/contexts/PlanningContext'
import { TourProvider } from '@/contexts/TourContext'
import { TrainingProvider } from '@/contexts/TrainingContext'
import TourOverlay from '@/components/tour/TourOverlay'
import { VoiceProvider } from '@/components/voice/VoiceProvider'
import ToastContainer from '@/components/ui/Toast'
import ApiErrorBridge from './ApiErrorBridge'
import { EntitlementsProvider } from '@/lib/entitlements'
import { CapabilitiesProvider } from '@/lib/capabilities'
import { UpgradeProvider } from '@/components/limits/UpgradeDialog'
import ReadOnlyBanner from './ReadOnlyBanner'
import VerifyEmailBanner from './VerifyEmailBanner'
import IdentitySync from './IdentitySync'
import TrialBanner from './TrialBanner'
import AppIntro from './AppIntro'
import SoundBoot from './SoundBoot'
import { PwaRegister } from './PwaRegister'
import MobileTabBar from '@/components/mobile/MobileTabBar'
import { MobileHeaderProvider } from '@/components/mobile/MobileHeaderContext'
import DesktopOnlyNotice from '@/components/mobile/DesktopOnlyNotice'
import { TenantFactsProvider } from '@/hooks/useTenantFacts'
import { useIsNarrow } from '@/hooks/useIsNarrow'

export default function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <AuthGuard>
      <EntitlementsProvider>
      <CapabilitiesProvider>
      <WarehousesProvider>
      <TenantFactsProvider>
      <PlanningProvider>
        <TrainingProvider>
        <ToastProvider>
          {/* Above ApiErrorBridge, which opens it when the backend answers
              PLAN_LIMIT_REACHED, and above the screens that open it by hand. */}
          <UpgradeProvider>
          <ConfirmProvider>
          <SidebarProvider>
            <SkuSearchProvider>
              <TourProvider>
                {/* Voice mode: signed-in shell only, never the landing or the
                    sign-in pages. Inside the router-aware providers it reads,
                    around the top bar (mic button) and the palette ("Modo de
                    voz"); it renders its own floating panel. */}
                <VoiceProvider>
                  <MobileHeaderProvider>
                    <Shell>{children}</Shell>
                  </MobileHeaderProvider>
                  <ToastContainer />
                  <ApiErrorBridge />
                  <SkuSearchOverlay />
                  {/* Last child, so its overlay sits above the app chrome but
                      below nothing that matters — it must never cover a toast
                      reporting that something failed. */}
                  <TourOverlay />
                </VoiceProvider>
              </TourProvider>
            </SkuSearchProvider>
          </SidebarProvider>
          </ConfirmProvider>
          </UpgradeProvider>
        </ToastProvider>
        </TrainingProvider>
      </PlanningProvider>
      </TenantFactsProvider>
      </WarehousesProvider>
      </CapabilitiesProvider>
      </EntitlementsProvider>
    </AuthGuard>
  )
}

/**
 * The chrome itself, split out only so it can call `useIsNarrow()` — the hook
 * has to run *inside* `SidebarProvider`, since the drawer trigger it renders
 * reads that context.
 *
 * Narrow viewports (≤768px) get the mobile shell instead of the desktop one:
 *   · no sidebar — a fixed bottom tab bar (components/mobile/MobileTabBar)
 *     carries the four daily screens, and its "Más" sheet everything else;
 *   · TopBar renders its compact mobile header (title, back, ⋯, bell);
 *   · `.app-shell-mobile` (globals.css) sizes the shell to the dynamic
 *     viewport and pads the scroll container by `--mobile-nav-h`, so the last
 *     row of any screen clears the tab bar;
 *   · `overflowX: hidden` on the scroll container, so one over-wide table
 *     cannot turn every vertical swipe into a fight with a sideways scroll.
 * Desktop renders exactly what it always has.
 */
/**
 * Loads the tenant's currency once, for the whole app.
 *
 * `formatMoney` reads a module-level value rather than a hook, because it is
 * called from chart builders and export helpers that are not components. Without
 * this, every screen would render the default (colones) until the user happened
 * to open Mi cuenta, and a dollar tenant would see the wrong symbol everywhere.
 *
 * Renders nothing and never blocks: the figures start in the default symbol and
 * settle a moment later, which beats holding the whole shell on one request.
 */
function CurrencyBoot() {
  useEffect(() => {
    getTenantCurrency({ silent: true })
      .then(d => setActiveCurrency(d.current))
      .catch(() => { /* keep the default rather than surfacing a toast */ })
  }, [])
  return null
}

function Shell({ children }: { children: React.ReactNode }) {
  const narrow   = useIsNarrow()
  const hasTabs  = useSectionTabs().length > 0
  const pathname = usePathname()

  return (
    <div className={narrow ? 'app-shell app-shell-mobile' : 'app-shell'}>
      <CurrencyBoot />
      <SoundBoot />
      <AppIntro />
      <PwaRegister />
      {!narrow && <Sidebar />}
      <div
        className="main-content"
        style={{
          ...(narrow ? { minWidth: 0 } : {}),
          // A screen sized to the viewport subtracts the analysis tab strip.
          ['--section-tabs-h' as string]: hasTabs ? `${SECTION_TABS_HEIGHT}px` : '0px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'stretch', flexShrink: 0, minWidth: 0 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <TopBar />
          </div>
        </div>
        <SectionTabs />
        <div
          className="page-content"
          style={narrow ? { overflowX: 'auto', padding: '12px 12px calc(var(--mobile-nav-h, 0px) + 16px)' } : undefined}
        >
          <TrialBanner />
          <ReadOnlyBanner />
          <VerifyEmailBanner />
          <IdentitySync />
          <DesktopOnlyNotice />
          {/* One entrance for every route, instead of the four screens that
              each hand-rolled their own fade at a different duration. Keyed on
              the pathname so it runs on navigation and not on every state
              update inside a screen. The banners stay outside: they are
              persistent chrome, not route content. */}
          <div key={pathname} className="page-enter">{children}</div>
        </div>
      </div>
      {narrow && <MobileTabBar />}
    </div>
  )
}
