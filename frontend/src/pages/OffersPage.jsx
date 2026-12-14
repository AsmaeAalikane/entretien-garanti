import React, { useEffect, useMemo, useState } from 'react';
import { useApp } from '../context/AppContext';
import {
  Sparkles,
  RotateCcw,
  Search,
  Filter,
  CheckCircle2,
  AlertCircle,
  Zap,
  User,
  Briefcase,
  Loader2,
  ExternalLink,
  MapPin,
  X,
  RefreshCw
} from 'lucide-react';

const DEFAULT_CITIES = ['Casablanca', 'Rabat', 'Marrakech', 'Agadir', 'Tanger', 'Remote'];
const DEFAULT_CONTRACTS = ['CDI', 'CDD', 'Stage', 'Freelance'];

const SCORE_OPTIONS = [
  { label: 'Tous les scores', value: 0 },
  { label: '50% et plus', value: 50 },
  { label: '70% et plus', value: 70 },
  { label: '80% et plus', value: 80 },
  { label: '90% et plus', value: 90 }
];

function getScoreBadgeClasses(badgeStyle) {
  if (badgeStyle === 'purple') return 'bg-[#6655F5] text-white';
  if (badgeStyle === 'navy') return 'bg-[#0E1E38] text-white';
  return 'bg-[#E0F2FE] text-[#0284C7]';
}

function getScoreBarColor(score) {
  if (score >= 85) return 'bg-[#6655F5]';
  if (score >= 70) return 'bg-[#0E1E38]';
  return 'bg-[#0284C7]';
}

function formatWorkMode(mode) {
  if (!mode || mode === 'non_specifie') return null;
  const map = {
    presentiel: 'Présentiel',
    hybride: 'Hybride',
    teletravail: 'Télétravail',
    remote: 'Télétravail'
  };
  return map[mode.toLowerCase()] || mode;
}

export default function OffersPage() {
  const {
    offers,
    offersLoading,
    offersError,
    offersMessage,
    userData,
    selectedOffer,
    setSelectedOffer,
    prepareApplication,
    navigateTo,
    isDemoMode,
    toggleDemoMode,
    launchMatching,
    fetchRecommendedOffers
  } = useApp();

  const [keyword, setKeyword] = useState('');
  const [city, setCity] = useState('Toutes les villes');
  const [contract, setContract] = useState('Tous les contrats');
  const [minScore, setMinScore] = useState(0);
  const [workMode, setWorkMode] = useState('Tous');
  const [hideApplied, setHideApplied] = useState(false);
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);
  const [activeOffer, setActiveOffer] = useState(selectedOffer || null);
  const [detailModalOffer, setDetailModalOffer] = useState(null);

  // Options dynamiques basées sur les offres chargées + valeurs de référence
  const cityOptions = useMemo(() => {
    const fromOffers = offers.map(o => o.city).filter(c => c && c !== 'Non spécifiée');
    return Array.from(new Set([...DEFAULT_CITIES, ...fromOffers]));
  }, [offers]);

  const contractOptions = useMemo(() => {
    const fromOffers = offers.map(o => o.contract).filter(c => c && c !== 'Non spécifié');
    return Array.from(new Set([...DEFAULT_CONTRACTS, ...fromOffers]));
  }, [offers]);

  // Filtrage complet côté client (poste/compétence, ville, contrat, score min, mode, déjà postulé)
  const filteredOffers = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    return offers.filter(offer => {
      if (kw) {
        const inTitle = (offer.title || '').toLowerCase().includes(kw);
        const inCompany = (offer.company || '').toLowerCase().includes(kw);
        const inSkills = (offer.skills || []).some(s => s.toLowerCase().includes(kw));
        if (!inTitle && !inCompany && !inSkills) return false;
      }

      if (city !== 'Toutes les villes') {
        if ((offer.city || '').toLowerCase() !== city.toLowerCase()) return false;
      }

      if (contract !== 'Tous les contrats') {
        if ((offer.contract || '').toLowerCase() !== contract.toLowerCase()) return false;
      }

      if (minScore > 0 && Number(offer.matchScore ?? 0) < minScore) {
        return false;
      }

      if (workMode !== 'Tous') {
        if ((offer.modeTravail || '').toLowerCase() !== workMode.toLowerCase()) return false;
      }

      if (hideApplied && offer.dejaCandidat) {
        return false;
      }

      return true;
    });
  }, [offers, keyword, city, contract, minScore, workMode, hideApplied]);

  // Synchroniser l'offre sélectionnée lorsque les résultats filtrés changent
  useEffect(() => {
    if (filteredOffers.length === 0) {
      setActiveOffer(null);
      return;
    }
    const stillVisible = activeOffer && filteredOffers.some(o => o.id === activeOffer.id);
    if (!stillVisible) {
      setActiveOffer(filteredOffers[0]);
    }
  }, [filteredOffers]);

  const currentOffer = activeOffer && filteredOffers.some(o => o.id === activeOffer.id)
    ? activeOffer
    : (filteredOffers[0] || null);

  const handleSelectOffer = (offer) => {
    setActiveOffer(offer);
    setSelectedOffer(offer);
  };

  const resetFilters = () => {
    setKeyword('');
    setCity('Toutes les villes');
    setContract('Tous les contrats');
    setMinScore(0);
    setWorkMode('Tous');
    setHideApplied(false);
  };

  const hasActiveFilters = Boolean(
    keyword.trim() ||
    city !== 'Toutes les villes' ||
    contract !== 'Tous les contrats' ||
    minScore > 0 ||
    workMode !== 'Tous' ||
    hideApplied
  );

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">

      {/* Top Bar */}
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
            type="button"
            onClick={toggleDemoMode}
            title={isDemoMode ? 'Cliquer pour revenir aux vraies offres API' : 'Cliquer pour afficher les offres de démonstration'}
            className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold border transition ${
              isDemoMode
                ? 'bg-[#EAF0FF] border-[#6655F5]/40 text-[#6655F5] hover:bg-[#dce5ff]'
                : 'bg-white border-[#D8E2F0] text-[#657895] hover:bg-gray-50 hover:text-[#142746]'
            }`}
          >
            <span className={`w-2 h-2 rounded-full ${isDemoMode ? 'bg-[#6655F5]' : 'bg-[#94A3B8]'}`}></span>
            <span>{isDemoMode ? 'Mode Démo : ON' : 'Mode Démo'}</span>
          </button>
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

        {/* Header Title & Action Buttons */}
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

          <div className="flex flex-wrap items-center gap-3 shrink-0 self-start md:self-auto">
            <button
              type="button"
              onClick={launchMatching}
              disabled={offersLoading}
              className="flex items-center gap-2 px-5 py-3 rounded-xl bg-[#6655F5] hover:bg-[#5544e0] disabled:opacity-60 text-white text-xs font-bold transition shadow-sm"
            >
              {offersLoading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Sparkles className="w-4 h-4" />
              )}
              <span>{offersLoading ? 'Calcul en cours...' : 'Lancer le matching IA'}</span>
            </button>

            <button
              type="button"
              onClick={() => navigateTo('upload_cv')}
              className="flex items-center gap-2 px-5 py-3 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm"
            >
              <RotateCcw className="w-4 h-4" />
              <span>Mettre à jour mon CV</span>
            </button>
          </div>
        </div>

        {/* Bannière d'erreur API (ex: aucun CV enregistré, formule ou erreur serveur) */}
        {offersError && !isDemoMode && (
          <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-bold text-amber-900">Information sur le matching</p>
                <p className="text-xs text-amber-800 mt-0.5">{offersError}</p>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => navigateTo('upload_cv')}
                className="px-3.5 py-2 rounded-xl bg-[#0E1E38] text-white text-xs font-bold hover:bg-[#19365F] transition"
              >
                Importer mon CV
              </button>
              <button
                type="button"
                onClick={toggleDemoMode}
                className="px-3.5 py-2 rounded-xl bg-white border border-amber-300 text-amber-900 text-xs font-semibold hover:bg-amber-100 transition"
              >
                Mode Démo
              </button>
            </div>
          </div>
        )}

        {/* Filter Card */}
        <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">

            {/* Poste ou mot-clé */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                Poste, entreprise ou compétence
              </label>
              <div className="relative">
                <Search className="w-4 h-4 text-[#657895] absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={keyword}
                  onChange={(e) => setKeyword(e.target.value)}
                  placeholder="Ex: Data Engineer, Python..."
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
                <option value="Toutes les villes">Toutes les villes</option>
                {cityOptions.map(c => (
                  <option key={c} value={c}>{c}</option>
                ))}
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
                <option value="Tous les contrats">Tous les contrats</option>
                {contractOptions.map(ct => (
                  <option key={ct} value={ct}>{ct}</option>
                ))}
              </select>
            </div>

            {/* Score minimum */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">Score minimum</label>
              <select
                value={minScore}
                onChange={(e) => setMinScore(Number(e.target.value))}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white"
              >
                {SCORE_OPTIONS.map(opt => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>

          </div>

          {/* Filtres avancés (dépliables) */}
          {showAdvancedFilters && (
            <div className="pt-4 border-t border-[#D8E2F0]/60 grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
              <div>
                <label className="block text-xs font-semibold text-[#142746] mb-1.5">Mode de travail</label>
                <select
                  value={workMode}
                  onChange={(e) => setWorkMode(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white"
                >
                  <option value="Tous">Tous les modes</option>
                  <option value="presentiel">Présentiel</option>
                  <option value="hybride">Hybride</option>
                  <option value="teletravail">Télétravail</option>
                </select>
              </div>

              <label className="flex items-center gap-2.5 text-xs font-semibold text-[#142746] cursor-pointer sm:mt-5">
                <input
                  type="checkbox"
                  checked={hideApplied}
                  onChange={(e) => setHideApplied(e.target.checked)}
                  className="rounded border-[#D8E2F0] text-[#6655F5] focus:ring-[#6655F5]"
                />
                <span>Masquer les offres déjà postulées</span>
              </label>
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-2 border-t border-[#D8E2F0]/60">
            <div className="flex flex-wrap items-center gap-3">
              {!isDemoMode && (
                <button
                  type="button"
                  onClick={fetchRecommendedOffers}
                  disabled={offersLoading}
                  className="flex items-center gap-2 px-5 py-2.5 bg-[#0E1E38] hover:bg-[#19365F] disabled:opacity-60 text-white text-xs font-bold rounded-xl transition"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${offersLoading ? 'animate-spin' : ''}`} />
                  <span>Actualiser</span>
                </button>
              )}

              <button
                type="button"
                onClick={() => setShowAdvancedFilters(prev => !prev)}
                className={`flex items-center gap-2 px-4 py-2.5 border rounded-xl text-xs font-semibold transition ${
                  showAdvancedFilters
                    ? 'border-[#6655F5] bg-[#EAF0FF] text-[#6655F5]'
                    : 'border-[#D8E2F0] text-[#142746] hover:bg-gray-50'
                }`}
              >
                <Filter className="w-3.5 h-3.5" />
                <span>Plus de filtres</span>
              </button>

              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={resetFilters}
                  className="px-3.5 py-2.5 text-xs font-semibold text-[#657895] hover:text-[#142746] transition"
                >
                  Réinitialiser
                </button>
              )}
            </div>

            <p className="text-xs text-[#657895] font-medium">
              {offersLoading
                ? 'Chargement des offres...'
                : `${filteredOffers.length} ${filteredOffers.length > 1 ? 'offres correspondent' : 'offre correspond'} à vos critères`}
            </p>
          </div>
        </div>

        {/* 2-Column Offers List & Score Visualizer */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">

          {/* Left Column: Offers Cards */}
          <div className="lg:col-span-8 space-y-4">
            {offersLoading ? (
              <div className="bg-white rounded-2xl p-12 text-center border border-[#D8E2F0] shadow-card">
                <Loader2 className="w-10 h-10 text-[#6655F5] animate-spin mx-auto mb-3" />
                <h3 className="text-base font-bold text-[#142746]">Analyse de compatibilité en cours...</h3>
                <p className="text-xs text-[#657895] mt-1">
                  Nous comparons votre profil CV avec les offres disponibles.
                </p>
              </div>
            ) : filteredOffers.length > 0 ? (
              filteredOffers.map((offer) => {
                const isSelected = currentOffer && currentOffer.id === offer.id;
                const modeLabel = formatWorkMode(offer.modeTravail);

                return (
                  <div
                    key={offer.id}
                    onClick={() => handleSelectOffer(offer)}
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
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="text-base font-bold text-[#142746]">{offer.title}</h3>
                            {offer.dejaCandidat && (
                              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                                Déjà postulé
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-[#657895] mt-0.5">
                            {offer.company} · {offer.city} · {offer.contract}
                            {modeLabel ? ` · ${modeLabel}` : ''}
                          </p>
                        </div>
                      </div>

                      {/* Right: Match Score Badge */}
                      <div className={`px-4 py-2 rounded-xl text-center shrink-0 ${getScoreBadgeClasses(offer.badgeStyle)}`}>
                        <div className="text-sm font-extrabold">{offer.matchScore}%</div>
                        <div className="text-[10px] font-medium">{offer.matchCategory}</div>
                      </div>
                    </div>

                    <p className="text-xs text-[#657895] leading-relaxed my-4">
                      {offer.description}
                    </p>

                    {/* Skills pills (distinction acquises / manquantes) */}
                    <div className="flex flex-wrap gap-2 mb-5">
                      {(offer.skills || []).map((skill, idx) => {
                        const isMissing = (offer.missingSkills || []).includes(skill);
                        return (
                          <span
                            key={idx}
                            className={`px-3 py-1 rounded-full text-xs font-semibold ${
                              isMissing
                                ? 'bg-amber-50 text-amber-800 border border-amber-200'
                                : 'bg-[#EAF0FF] text-[#142F59]'
                            }`}
                            title={isMissing ? 'Compétence demandée absente de votre profil' : 'Compétence présente'}
                          >
                            {skill}
                          </span>
                        );
                      })}
                    </div>

                    {/* Card Actions */}
                    <div className="flex flex-wrap items-center gap-3 pt-3 border-t border-[#D8E2F0]/60">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleSelectOffer(offer);
                          setDetailModalOffer(offer);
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

                      {offer.url && (
                        <a
                          href={offer.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="ml-auto inline-flex items-center gap-1.5 text-xs font-semibold text-[#6655F5] hover:underline"
                        >
                          <span>Offre originale</span>
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      )}
                    </div>
                  </div>
                );
              })
            ) : (
              <div className="bg-white rounded-2xl p-12 text-center border border-dashed border-[#D8E2F0]">
                <Briefcase className="w-12 h-12 text-[#657895]/50 mx-auto mb-3" />
                <h3 className="text-base font-bold text-[#142746]">
                  {offers.length === 0
                    ? 'Aucune offre recommandée pour le moment'
                    : 'Aucune offre ne correspond à vos filtres'}
                </h3>
                <p className="text-xs text-[#657895] mt-1 max-w-md mx-auto">
                  {offers.length === 0
                    ? (offersMessage || "Importez votre CV puis lancez le matching IA pour découvrir les offres compatibles.")
                    : "Essayez d'élargir la ville, le type de contrat ou de baisser le score minimum."}
                </p>
                <div className="mt-5 flex flex-wrap justify-center gap-3">
                  {offers.length === 0 ? (
                    <>
                      <button
                        type="button"
                        onClick={launchMatching}
                        className="text-xs font-bold px-4 py-2.5 bg-[#6655F5] text-white rounded-xl hover:bg-[#5544e0] transition"
                      >
                        Lancer le matching IA
                      </button>
                      <button
                        type="button"
                        onClick={toggleDemoMode}
                        className="text-xs font-semibold px-4 py-2.5 bg-[#EAF0FF] text-[#6655F5] rounded-xl hover:bg-[#d8d4fd] transition"
                      >
                        Afficher les offres de démonstration
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={resetFilters}
                      className="text-xs font-semibold px-4 py-2.5 bg-[#EAF0FF] text-[#6655F5] rounded-xl hover:bg-[#d8d4fd] transition"
                    >
                      Réinitialiser les filtres
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Right Column: Visualiseur de Score & Profil */}
          <div className="lg:col-span-4 space-y-6 lg:sticky lg:top-28">

            {/* Card 1: Visualiseur du score (Pourquoi ce matching ?) */}
            {currentOffer ? (
              <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-5">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-xl bg-[#6655F5] text-white flex items-center justify-center shrink-0">
                      <Zap className="w-4 h-4" />
                    </div>
                    <div>
                      <h4 className="text-sm font-bold text-[#142746]">Visualiseur du score</h4>
                      <p className="text-xs text-[#657895]">{currentOffer.company}</p>
                    </div>
                  </div>
                  <span className="text-lg font-extrabold text-[#6655F5]">
                    {currentOffer.matchScore}%
                  </span>
                </div>

                {/* Jauge globale */}
                <div>
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-semibold text-[#142746]">Score de compatibilité global</span>
                    <span className="font-bold text-[#142746]">{currentOffer.matchCategory}</span>
                  </div>
                  <div className="w-full bg-[#EAF0FF] h-2.5 rounded-full overflow-hidden">
                    <div
                      className={`${getScoreBarColor(currentOffer.matchScore)} h-full rounded-full transition-all duration-300`}
                      style={{ width: `${Math.min(100, Math.max(0, currentOffer.matchScore))}%` }}
                    ></div>
                  </div>
                </div>

                {/* Progression compétences correspondantes */}
                <div>
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-semibold text-[#142746]">Compétences correspondantes</span>
                    <span className="font-bold text-[#6655F5]">
                      {currentOffer.whyMatch?.matchingSkillsCount || '—'}
                    </span>
                  </div>
                  <div className="w-full bg-[#EAF0FF] h-2 rounded-full overflow-hidden">
                    <div
                      className="bg-[#6655F5] h-full rounded-full transition-all duration-300"
                      style={{ width: `${currentOffer.whyMatch?.progress ?? 0}%` }}
                    ></div>
                  </div>
                </div>

                {/* Correspondance géographique */}
                {currentOffer.villeCorrespond !== null && currentOffer.villeCorrespond !== undefined && (
                  <div className="flex items-center gap-2 text-xs px-3 py-2 rounded-xl bg-[#F6F8FC] border border-[#D8E2F0]">
                    <MapPin className={`w-4 h-4 shrink-0 ${currentOffer.villeCorrespond ? 'text-emerald-600' : 'text-amber-500'}`} />
                    <span className="text-[#142746]">
                      {currentOffer.villeCorrespond
                        ? `Localisation compatible (${currentOffer.city})`
                        : `Localisation (${currentOffer.city}) hors mobilité déclarée`}
                    </span>
                  </div>
                )}

                {/* Explications */}
                <div className="space-y-3 pt-1 text-xs">
                  <div className="flex items-start gap-2.5 text-[#142746]">
                    <CheckCircle2 className="w-4 h-4 text-[#6655F5] shrink-0 mt-0.5" />
                    <span className="leading-relaxed">
                      {currentOffer.whyMatch?.positiveReason || 'Votre profil correspond aux critères principaux du poste.'}
                    </span>
                  </div>

                  <div className="flex items-start gap-2.5 text-[#657895]">
                    <AlertCircle className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                    <span className="leading-relaxed">
                      {currentOffer.whyMatch?.improvementArea || 'Aucun écart critique détecté.'}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => setDetailModalOffer(currentOffer)}
                  className="w-full py-2.5 rounded-xl bg-[#EAF0FF] hover:bg-[#d8d4fd] text-[#6655F5] text-xs font-bold transition"
                >
                  Analyser cette offre
                </button>
              </div>
            ) : null}

            {/* Card 2: Profil prêt */}
            <div className="bg-[#0E1E38] text-white rounded-2xl p-6 shadow-xl space-y-4">
              <h4 className="text-sm font-bold text-white">
                Votre profil est prêt à {userData.completionPercentage || (isDemoMode ? 86 : 0)}%
              </h4>
              <p className="text-xs text-[#8A9EB8] leading-relaxed">
                Complétez vos compétences ou importez votre CV pour améliorer la précision du matching IA.
              </p>
              <button
                type="button"
                onClick={() => navigateTo('profile')}
                className="w-full py-2.5 bg-white hover:bg-gray-100 text-[#0E1E38] rounded-xl text-xs font-bold transition shadow-sm"
              >
                Compléter mon profil
              </button>
            </div>

          </div>

        </div>

      </div>

      {/* Modale d'analyse détaillée de l'offre */}
      {detailModalOffer && (
        <div
          className="fixed inset-0 z-50 bg-[#0E1E38]/50 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setDetailModalOffer(null)}
        >
          <div
            className="bg-white rounded-2xl max-w-2xl w-full p-6 border border-[#D8E2F0] shadow-2xl space-y-5 max-h-[85vh] overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <span className={`inline-block px-3 py-1 rounded-full text-xs font-bold mb-2 ${getScoreBadgeClasses(detailModalOffer.badgeStyle)}`}>
                  Score de matching : {detailModalOffer.matchScore}% · {detailModalOffer.matchCategory}
                </span>
                <h2 className="text-xl font-extrabold text-[#142746]">{detailModalOffer.title}</h2>
                <p className="text-xs text-[#657895] mt-1">
                  {detailModalOffer.company} · {detailModalOffer.city} · {detailModalOffer.contract}
                  {formatWorkMode(detailModalOffer.modeTravail) ? ` · ${formatWorkMode(detailModalOffer.modeTravail)}` : ''}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setDetailModalOffer(null)}
                className="p-2 rounded-xl hover:bg-gray-100 text-[#657895]"
                aria-label="Fermer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="bg-[#F6F8FC] rounded-xl p-4 border border-[#D8E2F0]">
              <p className="text-xs font-bold text-[#142746] mb-1">Synthèse du matching IA</p>
              <p className="text-xs text-[#657895] leading-relaxed">{detailModalOffer.description}</p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="p-4 rounded-xl border border-[#D8E2F0]">
                <p className="text-xs font-bold text-[#142746] mb-2">Compétences correspondantes</p>
                {(detailModalOffer.matchedSkills && detailModalOffer.matchedSkills.length > 0) ? (
                  <div className="flex flex-wrap gap-1.5">
                    {detailModalOffer.matchedSkills.map((s, i) => (
                      <span key={i} className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        {s}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#657895]">Basé sur la similarité sémantique globale.</p>
                )}
              </div>

              <div className="p-4 rounded-xl border border-[#D8E2F0]">
                <p className="text-xs font-bold text-[#142746] mb-2">Compétences à renforcer</p>
                {(detailModalOffer.missingSkills && detailModalOffer.missingSkills.length > 0) ? (
                  <div className="flex flex-wrap gap-1.5">
                    {detailModalOffer.missingSkills.map((s, i) => (
                      <span key={i} className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                        {s}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#657895]">Aucune compétence manquante détectée.</p>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-3 pt-2 border-t border-[#D8E2F0]">
              {detailModalOffer.url && (
                <a
                  href={detailModalOffer.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-[#D8E2F0] text-xs font-bold text-[#142746] hover:bg-gray-50 transition"
                >
                  <span>Ouvrir l'annonce</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}
              <button
                type="button"
                onClick={() => {
                  const target = detailModalOffer;
                  setDetailModalOffer(null);
                  prepareApplication(target);
                }}
                className="px-5 py-2.5 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition"
              >
                Préparer ma candidature
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
