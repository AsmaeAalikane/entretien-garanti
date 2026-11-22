import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { 
  Sparkles, 
  RotateCcw, 
  Search, 
  Filter, 
  CheckCircle2, 
  AlertCircle, 
  Zap, 
  ChevronRight,
  User,
  Briefcase
} from 'lucide-react';

export default function OffersPage() {
  const { 
    offers, 
    userData, 
    selectedOffer, 
    setSelectedOffer, 
    prepareApplication, 
    navigateTo,
    isDemoMode,
    toggleDemoMode
  } = useApp();

  const [keyword, setKeyword] = useState('');
  const [city, setCity] = useState('Toutes les villes');
  const [contract, setContract] = useState('Tous les contrats');
  const [minScore, setMinScore] = useState('70% et plus');
  const [activeOffer, setActiveOffer] = useState(selectedOffer || (offers.length > 0 ? offers[0] : null));

  // Filter offers
  const filteredOffers = offers.filter(offer => {
    if (keyword && !offer.title.toLowerCase().includes(keyword.toLowerCase()) && !offer.company.toLowerCase().includes(keyword.toLowerCase())) {
      return false;
    }
    if (city !== 'Toutes les villes' && offer.city !== city) {
      return false;
    }
    if (contract !== 'Tous les contrats' && offer.contract !== contract) {
      return false;
    }
    return true;
  });

  const currentOffer = activeOffer || (filteredOffers.length > 0 ? filteredOffers[0] : null);

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">
      
      {/* Top Bar matching screenshot */}
      <header className="h-20 bg-white border-b border-[#D8E2F0] px-8 flex items-center justify-between sticky top-0 z-30">
        <div 
          onClick={() => navigateTo('home')}
          className="flex items-center gap-3 cursor-pointer group"
        >
          <div className="w-10 h-10 rounded-xl bg-[#0E1E38] flex items-center justify-center text-white shadow-sm">
            <span className="font-extrabold text-sm">EG</span>
          </div>
          <div>
            <h1 className="font-bold text-base text-[#142746]">Entretien Garanti</h1>
            <p className="text-xs text-[#657895]">Espace candidat</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => navigateTo('profile')}
            className="flex items-center gap-2 px-4 py-2 border border-[#D8E2F0] rounded-xl text-xs font-semibold text-[#142746] hover:bg-gray-50 transition"
          >
            <User className="w-4 h-4 text-[#657895]" />
            <span>Mon profil</span>
          </button>
          <img
            src={userData.avatar || "/assets/salma_avatar.png"}
            alt="Profil"
            className="w-10 h-10 rounded-full object-cover border border-[#D8E2F0] cursor-pointer"
            onClick={() => navigateTo('profile')}
            onError={(e) => {
              e.target.onerror = null;
              e.target.src = "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150&auto=format&fit=crop&q=80";
            }}
          />
        </div>
      </header>

      {/* Main Content */}
      <div className="p-8 max-w-7xl mx-auto w-full space-y-8">
        
        {/* Header Title & CTA Button */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              MATCHING INTELLIGENT
            </p>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#142746] tracking-tight">
              Des opportunités adaptées à votre profil.
            </h1>
            <p className="text-sm text-[#657895] mt-1">
              Explorez les offres classées selon la compatibilité avec votre CV et vos préférences.
            </p>
          </div>

          <button
            onClick={() => navigateTo('upload_cv')}
            className="flex items-center gap-2 px-5 py-3 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm shrink-0 self-start md:self-auto"
          >
            <RotateCcw className="w-4 h-4" />
            <span>Mettre à jour mon CV</span>
          </button>
        </div>

        {/* Filter Card matching screenshot */}
        <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            
            {/* Poste ou mot-clé */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">Poste ou mot-clé</label>
              <div className="relative">
                <Search className="w-4 h-4 text-[#657895] absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={keyword}
                  onChange={(e) => setKeyword(e.target.value)}
                  placeholder="Data Analyst"
                  className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                />
              </div>
            </div>

            {/* Ville */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">Ville</label>
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white"
              >
                <option>Toutes les villes</option>
                <option>Casablanca</option>
                <option>Rabat</option>
                <option>Marrakech</option>
                <option>Remote</option>
              </select>
            </div>

            {/* Contrat */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">Contrat</label>
              <select
                value={contract}
                onChange={(e) => setContract(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white"
              >
                <option>Tous les contrats</option>
                <option>CDI</option>
                <option>CDD</option>
                <option>Stage</option>
              </select>
            </div>

            {/* Score minimum */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">Score minimum</label>
              <select
                value={minScore}
                onChange={(e) => setMinScore(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white"
              >
                <option>70% et plus</option>
                <option>80% et plus</option>
                <option>90% et plus</option>
              </select>
            </div>

          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-2 border-t border-[#D8E2F0]/60">
            <div className="flex items-center gap-3">
              <button
                type="button"
                className="px-5 py-2.5 bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold rounded-xl transition"
              >
                Rechercher
              </button>
              <button
                type="button"
                className="flex items-center gap-2 px-4 py-2.5 border border-[#D8E2F0] rounded-xl text-xs font-semibold text-[#142746] hover:bg-gray-50 transition"
              >
                <Filter className="w-3.5 h-3.5 text-[#657895]" />
                <span>Plus de filtres</span>
              </button>
            </div>

            <p className="text-xs text-[#657895] font-medium">
              {filteredOffers.length > 0 ? '18 offres correspondent à votre profil' : '0 offre trouvée'}
            </p>
          </div>
        </div>

        {/* 2-Column Offers List & Why this match */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          
          {/* Left Column: Offers Cards */}
          <div className="lg:col-span-8 space-y-4">
            {filteredOffers.length > 0 ? (
              filteredOffers.map((offer) => {
                const isSelected = currentOffer && currentOffer.id === offer.id;
                return (
                  <div
                    key={offer.id}
                    onClick={() => setActiveOffer(offer)}
                    className={`bg-white rounded-2xl p-6 border transition-card cursor-pointer ${
                      isSelected 
                        ? 'border-[#6655F5] shadow-md ring-1 ring-[#6655F5]' 
                        : 'border-[#D8E2F0] hover:border-[#6655F5]/60 shadow-card'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      
                      {/* Left: Initials and title */}
                      <div className="flex items-start gap-4">
                        <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#142F59] font-bold text-sm shrink-0">
                          {offer.companyInitials}
                        </div>
                        <div>
                          <h3 className="text-base font-bold text-[#142746]">{offer.title}</h3>
                          <p className="text-xs text-[#657895] mt-0.5">
                            {offer.company} · {offer.city} · {offer.contract}
                          </p>
                        </div>
                      </div>

                      {/* Right: Match Score Badge matching screenshot */}
                      <div className={`px-4 py-2 rounded-xl text-center shrink-0 ${
                        offer.badgeStyle === 'purple' 
                          ? 'bg-[#6655F5] text-white' 
                          : offer.badgeStyle === 'navy'
                          ? 'bg-[#0E1E38] text-white'
                          : 'bg-[#E0F2FE] text-[#0284C7]'
                      }`}>
                        <div className="text-sm font-extrabold">{offer.matchScore}%</div>
                        <div className="text-[10px] font-medium">{offer.matchCategory}</div>
                      </div>

                    </div>

                    <p className="text-xs text-[#657895] leading-relaxed my-4">
                      {offer.description}
                    </p>

                    {/* Skills pills */}
                    <div className="flex flex-wrap gap-2 mb-5">
                      {offer.skills.map((skill, idx) => (
                        <span 
                          key={idx}
                          className="px-3 py-1 rounded-full text-xs font-semibold bg-[#EAF0FF] text-[#142F59]"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>

                    {/* Card Actions */}
                    <div className="flex items-center gap-3 pt-3 border-t border-[#D8E2F0]/60">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setActiveOffer(offer);
                        }}
                        className="py-2.5 px-4 rounded-xl border border-[#D8E2F0] text-xs font-bold text-[#142746] hover:bg-gray-50 transition"
                      >
                        Voir les détails
                      </button>

                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          prepareApplication(offer);
                        }}
                        className="py-2.5 px-4 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm"
                      >
                        Préparer ma candidature
                      </button>
                    </div>

                  </div>
                );
              })
            ) : (
              <div className="bg-white rounded-2xl p-12 text-center border border-dashed border-[#D8E2F0]">
                <Briefcase className="w-12 h-12 text-[#657895]/50 mx-auto mb-3" />
                <h3 className="text-base font-bold text-[#142746]">Aucune offre ne correspond à vos filtres</h3>
                <p className="text-xs text-[#657895] mt-1 max-w-sm mx-auto">
                  La liste sera dynamiquement alimentée dès que l'étudiant responsable du scraping aura branché l'API.
                </p>
                <button
                  onClick={toggleDemoMode}
                  className="mt-4 text-xs font-semibold px-4 py-2 bg-[#EAF0FF] text-[#6655F5] rounded-lg hover:bg-[#d8d4fd] transition"
                >
                  Afficher les offres de démonstration
                </button>
              </div>
            )}
          </div>

          {/* Right Column: Pourquoi ce matching & Profil prêt à 86% */}
          <div className="lg:col-span-4 space-y-6">
            
            {/* Card 1: Pourquoi ce matching ? */}
            {currentOffer ? (
              <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-[#6655F5] text-white flex items-center justify-center shrink-0">
                    <Zap className="w-4 h-4" />
                  </div>
                  <div>
                    <h4 className="text-sm font-bold text-[#142746]">Pourquoi ce matching ?</h4>
                    <p className="text-xs text-[#657895]">Pour {currentOffer.company}</p>
                  </div>
                </div>

                {/* Compatibility Stats */}
                <div className="pt-2">
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-semibold text-[#142746]">Compétences correspondantes</span>
                    <span className="font-bold text-[#6655F5]">{currentOffer.whyMatch?.matchingSkillsCount || '4 sur 5'}</span>
                  </div>
                  <div className="w-full bg-[#EAF0FF] h-2 rounded-full overflow-hidden">
                    <div 
                      className="bg-[#6655F5] h-full rounded-full"
                      style={{ width: `${currentOffer.whyMatch?.progress || 80}%` }}
                    ></div>
                  </div>
                </div>

                {/* Bullet explanations */}
                <div className="space-y-3 pt-2 text-xs">
                  <div className="flex items-start gap-2.5 text-[#142746]">
                    <CheckCircle2 className="w-4 h-4 text-[#6655F5] shrink-0 mt-0.5" />
                    <span className="leading-relaxed">
                      {currentOffer.whyMatch?.positiveReason || 'Votre expérience en analyse de données et SQL est particulièrement pertinente.'}
                    </span>
                  </div>

                  <div className="flex items-start gap-2.5 text-[#657895]">
                    <AlertCircle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                    <span className="leading-relaxed">
                      {currentOffer.whyMatch?.improvementArea || 'À renforcer : connaissance de Snowflake, non indispensable.'}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  className="w-full py-2.5 rounded-xl bg-[#EAF0FF] hover:bg-[#d8d4fd] text-[#6655F5] text-xs font-bold transition mt-2"
                >
                  Analyser cette offre
                </button>
              </div>
            ) : null}

            {/* Card 2: Votre profil est prêt à 86% (Dark navy card as in screenshot) */}
            <div className="bg-[#0E1E38] text-white rounded-2xl p-6 shadow-xl space-y-4">
              <h4 className="text-sm font-bold text-white">
                Votre profil est prêt à {userData.completionPercentage || (isDemoMode ? 86 : 0)}%
              </h4>
              <p className="text-xs text-[#8A9EB8] leading-relaxed">
                Ajoutez une certification pour améliorer la précision des recommandations.
              </p>
              <button
                onClick={() => navigateTo('profile')}
                className="w-full py-2.5 bg-white hover:bg-gray-100 text-[#0E1E38] rounded-xl text-xs font-bold transition shadow-sm"
              >
                Compléter mon profil
              </button>
            </div>

          </div>

        </div>

      </div>

    </div>
  );
}
