import React from 'react';
import { useApp } from '../context/AppContext';
import { 
  LayoutDashboard, 
  User, 
  FileText, 
  Briefcase, 
  Clock, 
  FolderCheck, 
  LogOut, 
  Sparkles 
} from 'lucide-react';

export default function Sidebar() {
  const { currentPage, navigateTo, logout, isDemoMode, toggleDemoMode } = useApp();

  const menuItems = [
    { id: 'dashboard', label: "Vue d'ensemble", icon: LayoutDashboard },
    { id: 'profile', label: "Mon profil", icon: User },
    { id: 'upload_cv', label: "Mon CV", icon: FileText },
    { id: 'offers', label: "Offres recommandées", icon: Briefcase },
    { id: 'history', label: "Historique", icon: Clock },
    { id: 'documents', label: "Documents générés", icon: FolderCheck },
  ];

  return (
    <aside className="w-64 bg-[#0E1E38] text-white flex flex-col justify-between min-h-screen shrink-0 border-r border-[#19365F]/40 select-none">
      
      {/* Top Branding */}
      <div>
        <div 
          onClick={() => navigateTo('home')}
          className="p-6 cursor-pointer flex items-start gap-3 group"
          title="Retour à l'accueil"
        >
          <div className="w-10 h-10 rounded-xl bg-white flex items-center justify-center text-[#0E1E38] font-bold text-lg shadow-sm transition-transform group-hover:scale-105">
            <span className="font-extrabold tracking-tight">EG</span>
          </div>
          <div>
            <h1 className="font-bold text-[16px] text-white tracking-tight leading-tight group-hover:text-purple-200 transition-colors">
              Entretien Garanti
            </h1>
            <p className="text-xs text-[#8A9EB8] font-medium mt-0.5">
              Espace candidat
            </p>
          </div>
        </div>

        {/* Navigation Menu */}
        <nav className="px-4 py-4 space-y-1.5">
          {menuItems.map((item) => {
            const Icon = item.icon;
            const isActive = currentPage === item.id;
            
            return (
              <button
                key={item.id}
                onClick={() => navigateTo(item.id)}
                className={`w-full flex items-center gap-3.5 px-4 py-3 rounded-xl text-[14px] font-medium transition-all text-left ${
                  isActive
                    ? 'bg-white text-[#142746] font-semibold shadow-sm'
                    : 'text-[#94A3B8] hover:text-white hover:bg-[#19365F]/50'
                }`}
              >
                <Icon className={`w-5 h-5 shrink-0 ${isActive ? 'text-[#142F59]' : 'text-[#8A9EB8]'}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Footer & Logout */}
      <div className="p-4 border-t border-[#19365F]/50 space-y-2">
        {/* Toggle mode pill */}
        <div className="px-3 py-2 bg-[#142F59]/50 rounded-lg text-xs text-[#8A9EB8] flex items-center justify-between">
          <span>Données :</span>
          <button
            onClick={toggleDemoMode}
            className="text-[11px] font-semibold text-purple-300 hover:text-white underline cursor-pointer"
          >
            {isDemoMode ? 'Démo (Screens)' : 'Initial (0 & Vide)'}
          </button>
        </div>

        {/* Déconnexion */}
        <button
          onClick={logout}
          className="w-full flex items-center gap-3.5 px-4 py-3 rounded-xl text-[14px] font-medium text-[#94A3B8] hover:text-red-400 hover:bg-[#19365F]/40 transition-colors text-left"
        >
          <LogOut className="w-5 h-5 shrink-0" />
          <span>Déconnexion</span>
        </button>
      </div>

    </aside>
  );
}
