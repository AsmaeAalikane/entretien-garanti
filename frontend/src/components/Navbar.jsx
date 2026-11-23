import React from 'react';
import { useApp } from '../context/AppContext';
import { Sparkles, Globe } from 'lucide-react';

// Simple translations for navbar text
const t = {
  en: {
    features: 'Features',
    howItWorks: 'How it works',
    login: 'Log in',
    getStarted: 'Get started',
    mySpace: 'My Space',
    logout: 'Log out',
  },
  fr: {
    features: 'Fonctionnalités',
    howItWorks: 'Comment ça marche',
    login: 'Connexion',
    getStarted: 'Commencer gratuitement',
    mySpace: 'Mon Espace',
    logout: 'Déconnexion',
  },
};

export default function Navbar() {
  const { navigateTo, isAuthenticated, logout, language, toggleLanguage } = useApp();

  const tr = t[language] || t.en;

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
            onClick={() => scrollToSection('features')} 
            className="hover:text-[#142F59] transition-colors"
          >
            {tr.features}
          </button>
          <button 
            onClick={() => scrollToSection('how-it-works')} 
            className="hover:text-[#142F59] transition-colors"
          >
            {tr.howItWorks}
          </button>
        </nav>

        {/* Right CTA / Controls */}
        <div className="flex items-center gap-3 shrink-0">
          
          {/* Language switcher — when English show 'FR' to switch to French, when French show 'EN' to switch to English */}
          <button
            onClick={toggleLanguage}
            className="flex items-center justify-center text-xs font-semibold text-[#657895] bg-[#F6F8FC] border border-[#D8E2F0] rounded-full px-3 py-1.5 gap-1.5 hover:text-[#142F59] hover:border-[#B9CEEA] transition-colors cursor-pointer w-16 shrink-0 select-none"
            title={language === 'en' ? 'Passer en français' : 'Switch to English'}
          >
            <Globe className="w-3.5 h-3.5 shrink-0" />
            <span className="w-5 text-center">{language === 'en' ? 'FR' : 'EN'}</span>
          </button>

          {isAuthenticated ? (
            <div className="flex items-center gap-3 shrink-0">
              <button
                onClick={() => navigateTo('dashboard')}
                className="bg-[#142F59] hover:bg-[#19365F] text-white px-5 py-2.5 rounded-lg text-sm font-semibold transition shadow-sm w-32 text-center shrink-0"
              >
                {tr.mySpace}
              </button>
              <button
                onClick={logout}
                className="text-[#657895] hover:text-red-600 text-sm font-medium w-28 text-center shrink-0"
              >
                {tr.logout}
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => navigateTo('login')}
                className="text-sm font-semibold text-[#142746] hover:text-[#6655F5] transition py-2 px-3 w-28 text-center shrink-0"
              >
                {tr.login}
              </button>
              <button
                onClick={() => navigateTo('signup')}
                className="bg-[#142F59] hover:bg-[#19365F] text-white py-2.5 px-4 rounded-lg text-sm font-semibold transition shadow-sm w-52 text-center shrink-0"
              >
                {tr.getStarted}
              </button>
            </div>
          )}

        </div>

      </div>
    </header>
  );
}
