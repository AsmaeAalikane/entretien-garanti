import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { 
  LayoutDashboard, 
  User, 
  FileText, 
  Briefcase, 
  Clock, 
  FolderCheck, 
  LogOut, 
  Sparkles,
  ChevronLeft,
  ChevronRight,
  ClipboardList
} from 'lucide-react';

export default function Sidebar() {
  const { currentPage, navigateTo, logout, isDemoMode, toggleDemoMode } = useApp();
  const [isCollapsed, setIsCollapsed] = useState(false);

  const menuItems = [
    { id: 'dashboard', label: "Vue d'ensemble", icon: LayoutDashboard },
    { id: 'profile', label: "Mon profil", icon: User },
    { id: 'upload_cv', label: "Mon CV", icon: FileText },
    { id: 'offers', label: "Offres recommandées", icon: Briefcase },
    { id: 'history', label: "Historique", icon: Clock },
    { id: 'suivi', label: "Suivi des candidatures", icon: ClipboardList },
    { id: 'documents', label: "Documents générés", icon: FolderCheck },
  ];

  return (
    <aside className={`${isCollapsed ? 'w-16' : 'w-64'} bg-[#0E1E38] text-white flex flex-col justify-between h-screen sticky top-0 shrink-0 border-r border-[#19365F]/40 select-none transition-all duration-300 z-40`}>
      
      {/* Top Branding & Navigation */}
      <div className="flex flex-col min-h-0 flex-1 overflow-y-auto">
        {/* Logo + Collapse button row */}
        <div className="flex items-center justify-between p-3 pt-4 shrink-0">
          {!isCollapsed && (
            <div 
              onClick={() => navigateTo('home')}
              className="flex items-center gap-3 cursor-pointer group flex-1 min-w-0"
              title="Retour à l'accueil"
            >
              <div className="w-10 h-10 rounded-xl bg-white flex items-center justify-center text-[#0E1E38] font-bold text-lg shadow-sm transition-transform group-hover:scale-105 shrink-0">
                <span className="font-extrabold tracking-tight">EG</span>
              </div>
              <div className="min-w-0">
                <h1 className="font-bold text-[14px] text-white tracking-tight leading-tight group-hover:text-purple-200 transition-colors truncate">
                  Entretien Garanti
                </h1>
                <p className="text-xs text-[#8A9EB8] font-medium mt-0.5">
                  Espace candidat
                </p>
              </div>
            </div>
          )}

          {isCollapsed && (
            <div 
              onClick={() => navigateTo('home')}
              className="w-10 h-10 rounded-xl bg-white flex items-center justify-center text-[#0E1E38] font-bold shadow-sm cursor-pointer hover:scale-105 transition-transform mx-auto"
              title="Retour à l'accueil"
            >
              <span className="font-extrabold tracking-tight text-sm">EG</span>
            </div>
          )}
        </div>

        {/* Collapse toggle button */}
        <div className={`px-3 pb-2 shrink-0 ${isCollapsed ? 'flex justify-center' : 'flex justify-end'}`}>
          <button
            onClick={() => setIsCollapsed(!isCollapsed)}
            className="w-7 h-7 rounded-lg bg-[#142F59]/60 hover:bg-[#19365F] flex items-center justify-center transition-colors"
            title={isCollapsed ? 'Agrandir le menu' : 'Réduire le menu'}
          >
            {isCollapsed
              ? <ChevronRight className="w-4 h-4 text-[#8A9EB8]" />
              : <ChevronLeft className="w-4 h-4 text-[#8A9EB8]" />
            }
          </button>
        </div>

        {/* Navigation Menu */}
        <nav className="px-2 py-2 space-y-1">
          {menuItems.map((item) => {
            const Icon = item.icon;
            const isActive = currentPage === item.id;
            
            return (
              <button
                key={item.id}
                onClick={() => navigateTo(item.id)}
                title={isCollapsed ? item.label : ''}
                className={`w-full flex items-center ${isCollapsed ? 'justify-center px-2' : 'gap-3.5 px-4'} py-3 rounded-xl text-[14px] font-medium transition-all text-left ${
                  isActive
                    ? 'bg-white text-[#142746] font-semibold shadow-sm'
                    : 'text-[#94A3B8] hover:text-white hover:bg-[#19365F]/50'
                }`}
              >
                <Icon className={`w-5 h-5 shrink-0 ${isActive ? 'text-[#142F59]' : 'text-[#8A9EB8]'}`} />
                {!isCollapsed && <span>{item.label}</span>}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Footer & Logout — always fixed at the bottom of the screen */}
      <div className="p-2 border-t border-[#19365F]/50 shrink-0 bg-[#0E1E38]">
        <button
          onClick={logout}
          title={isCollapsed ? 'Déconnexion' : ''}
          className={`w-full flex items-center ${isCollapsed ? 'justify-center px-2' : 'gap-3.5 px-4'} py-3 rounded-xl text-[14px] font-medium text-[#94A3B8] hover:text-red-400 hover:bg-[#19365F]/40 transition-colors text-left`}
        >
          <LogOut className="w-5 h-5 shrink-0" />
          {!isCollapsed && <span>Déconnexion</span>}
        </button>
      </div>

    </aside>
  );
}
