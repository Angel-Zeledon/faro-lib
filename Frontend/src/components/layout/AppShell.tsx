'use client'
import { useEffect } from 'react'
import { usePathname } from 'next/navigation'
import { getTenantCurrency } from '@/lib/api'
import { setActiveCurrency } from '@/lib/currency'
import Sidebar from './Sidebar'
import NavRail from './NavRail'
import TopBar from './TopBar'
import SectionTabs, { sectionTabsHeight, useSectionTabs } from './SectionTabs'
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
import { useBreakpoint } from '@/hooks/useBreakpoint'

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
 * The chrome itself, split out so it can read the tier inside the providers
 * its navigation uses (the rail's drawer reads SidebarContext).
 *
 * One navigation per tier (lib/breakpoints.ts):
 *   · phone (<700px): no sidebar. A fixed bottom tab bar
 *     (components/mobile/MobileTabBar) carries the four daily screens, and its
 *     "Más" sheet everything else; TopBar renders its compact header
 *     (title, back, search, ⋯, bell); `--mobile-nav-h` pads the scroll
 *     container so the last row of any screen clears the tab bar;
 *   · tablet (700-1279px): a 72px rail (NavRail) and a full-width content
 *     area; its "Más" opens the full sidebar as a drawer;
 *   · desktop (1280px and up): the sidebar column, exactly what it always was.
 *
 * `.shell-phone`, `.shell-tablet` and `.shell-desktop` name the tier on the
 * container. The tier comes from JavaScript one paint after mount, so the
 * layout-critical rules (which navigation takes space, the tab bar's padding)
 * are also written as media queries in globals.css ("Responsive: shell") and
 * the first paint is already right.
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
  const tier     = useBreakpoint()
  const narrow   = tier === 'phone'
  const hasTabs  = useSectionTabs().length > 0
  const pathname = usePathname()

  return (
    <div className={`app-shell shell-${tier}${narrow ? ' app-shell-mobile' : ''}`}>
      <CurrencyBoot />
      <SoundBoot />
      <AppIntro />
      <PwaRegister />
      {tier === 'desktop' && <Sidebar />}
      {tier === 'tablet' && <NavRail />}
      <div
        className="main-content"
        style={{
          ...(tier !== 'desktop' ? { minWidth: 0 } : {}),
          // A screen sized to the viewport subtracts the analysis tab strip.
          ['--section-tabs-h' as string]: hasTabs ? `${sectionTabsHeight(tier)}px` : '0px',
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
