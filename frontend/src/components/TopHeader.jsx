import React from 'react';
import { useApp } from '../context/AppContext';
import { Bell, Sparkles } from 'lucide-react';

export default function TopHeader({ 
  dateSubtitle = "Samedi 21 novembre", 
  title = "Bonjour Salma, bienvenue sur votre espace candidat !",
  breadcrumb = null
}) {
  const { userData, navigateTo, notification } = useApp();

  return (
    <header className="h-20 bg-white/80 backdrop-blur-sm border-b border-[#D8E2F0] px-8 flex items-center justify-between sticky top-0 z-30">
      
      {/* Left: Titles & Breadcrumb */}
      <div>
        {breadcrumb ? (
          <p className="text-xs font-semibold text-[#657895] tracking-wide mb-0.5">
            {breadcrumb}
          </p>
        ) : (
          <p className="text-xs font-medium text-[#657895] mb-0.5">
            {dateSubtitle}
          </p>
        )}
        <h2 className="text-lg md:text-xl font-bold text-[#142746] tracking-tight">
          {title}
        </h2>
      </div>

      {/* Right: Notification and Avatar */}
      <div className="flex items-center gap-4">
        
        {/* Notification Bell */}
        <button 
          className="relative w-10 h-10 rounded-full border border-[#D8E2F0] flex items-center justify-center text-[#657895] hover:bg-[#F6F8FC] hover:text-[#142746] transition-colors"
          title="Notifications"
        >
          <Bell className="w-5 h-5" />
          <span className="absolute top-2.5 right-2.5 w-2 h-2 rounded-full bg-[#6655F5]"></span>
        </button>

        {/* User Avatar */}
        <div 
          onClick={() => navigateTo('profile')}
          className="flex items-center gap-3 cursor-pointer p-1 rounded-full hover:ring-2 hover:ring-[#EAF0FF] transition-all"
          title="Voir mon profil"
        >
          <img 
            src={userData.avatar || "/assets/salma_avatar.png"} 
            alt={userData.name || "Candidat"} 
            className="w-10 h-10 rounded-full object-cover border border-[#D8E2F0]"
            onError={(e) => {
              e.target.onerror = null;
              e.target.src = "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150&auto=format&fit=crop&q=80";
            }}
          />
        </div>

      </div>

    </header>
  );
}
