import React from 'react';
import { useApp } from '../context/AppContext';
import { Sparkles, Moon, Sun, Globe } from 'lucide-react';

export default function Navbar() {
  const { navigateTo, isAuthenticated, logout, isDemoMode, toggleDemoMode } = useApp();

  const scrollToSection = (id) => {
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' });
    }
  };

  return (
    <header className="sticky top-0 z-50 bg-white/95 backdrop-blur-sm border-b border-[#D8E2F0]">
      <div className="max-w-7xl mx-auto px-6 h-20 flex items-center justify-between">
        
        {/* Logo EG Entretien Garanti */}
        <div 
          onClick={() => navigateTo('home')}
          className="flex items-center gap-3 cursor-pointer group"
        >
          <div className="w-10 h-10 rounded-xl bg-[#142F59] flex items-center justify-center text-white shadow-sm transition-transform group-hover:scale-105">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <span className="font-bold text-xl tracking-tight text-[#142746]">
            Entretien <span className="text-[#6655F5]">Garanti</span>
          </span>
        </div>

        {/* Navigation Links for Public Pages */}
        <nav className="hidden md:flex items-center gap-8 text-[15px] font-medium text-[#657895]">
          <button 
            onClick={() => { navigateTo('home'); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
            className="hover:text-[#142F59] transition-colors"
          >
            Accueil
          </button>
          <button 
            onClick={() => scrollToSection('features')} 
            className="hover:text-[#142F59] transition-colors"
          >
            Fonctionnalités
          </button>
          <button 
            onClick={() => scrollToSection('how-it-works')} 
            className="hover:text-[#142F59] transition-colors"
          >
            Comment ça marche
          </button>
          <button 
            onClick={() => scrollToSection('pricing')} 
            className="hover:text-[#142F59] transition-colors"
          >
            Formules
          </button>
        </nav>

        {/* Right CTA / Controls */}
        <div className="flex items-center gap-4">
          
          {/* Demo toggle switcher for professor evaluation */}
          <button
            onClick={toggleDemoMode}
            title="Bascule entre le mode Démo (données des 9 captures d'écran) et le mode Initial (cases vides & zéros pour la BD)"
            className={`text-xs px-2.5 py-1 rounded-full border transition-all flex items-center gap-1.5 font-medium ${
              isDemoMode 
                ? 'bg-[#EAF0FF] text-[#6655F5] border-[#D8D4FD]' 
                : 'bg-gray-100 text-gray-600 border-gray-200'
            }`}
          >
            <span className={`w-2 h-2 rounded-full ${isDemoMode ? 'bg-[#6655F5]' : 'bg-gray-400'}`}></span>
            {isDemoMode ? 'Mode Démo (Screenshots)' : 'Mode Initial (0 & Vide)'}
          </button>

          {/* Lang switcher */}
          <div className="hidden sm:flex items-center text-xs font-semibold text-[#657895] bg-[#F6F8FC] border border-[#D8E2F0] rounded-full px-2.5 py-1 gap-1">
            <Globe className="w-3.5 h-3.5" />
            <span>FR</span>
          </div>

          {/* Light/Dark mode indicator (Light default as requested) */}
          <button 
            className="w-8 h-8 rounded-full flex items-center justify-center text-[#657895] hover:bg-[#F6F8FC] border border-[#D8E2F0]"
            title="Thème Clair (défaut)"
          >
            <Sun className="w-4 h-4 text-amber-500" />
          </button>

          {isAuthenticated ? (
            <div className="flex items-center gap-3">
              <button
                onClick={() => navigateTo('dashboard')}
                className="bg-[#142F59] hover:bg-[#19365F] text-white px-5 py-2.5 rounded-lg text-sm font-semibold transition shadow-sm"
              >
                Mon Espace
              </button>
              <button
                onClick={logout}
                className="text-[#657895] hover:text-red-600 text-sm font-medium"
              >
                Déconnexion
              </button>
            </div>
          ) : (
            <>
              <button
                onClick={() => navigateTo('login')}
                className="text-sm font-semibold text-[#142746] hover:text-[#6655F5] transition px-3 py-2"
              >
                Connexion
              </button>
              <button
                onClick={() => navigateTo('signup')}
                className="bg-[#142F59] hover:bg-[#19365F] text-white px-5 py-2.5 rounded-lg text-sm font-semibold transition shadow-sm"
              >
                Commencer gratuitement
              </button>
            </>
          )}

        </div>

      </div>
    </header>
  );
}
