import { useState } from "react";
import { Outlet } from "react-router-dom";

import BrandSurface from "@/components/brand-surface";
import { Sidebar } from "@/components/sidebar";
import { MobileMenuButton } from "@/components/mobile-menu-button";

export default function ShellLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <BrandSurface contentClassName="flex h-screen w-full overflow-hidden" glow="soft">
      <MobileMenuButton onClick={() => setMobileMenuOpen(true)} />
      
      {/* Mobile overlay */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}
      
      <Sidebar 
        isMobileOpen={mobileMenuOpen}
        onMobileClose={() => setMobileMenuOpen(false)}
      />
      
      <div className="relative z-10 flex h-full flex-1 flex-col overflow-hidden">
        <main className="relative z-10 flex-1 min-w-0 overflow-x-hidden overflow-y-auto bg-transparent">
          <Outlet />
        </main>
      </div>
    </BrandSurface>
  );
}
