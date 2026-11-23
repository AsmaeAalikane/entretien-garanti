import React from 'react';
import { useApp } from '../context/AppContext';
import TopHeader from '../components/TopHeader';
import { 
  Layers, 
  Send, 
  MessageSquare, 
  Calendar, 
  CheckCircle2, 
  Zap, 
  ArrowRight,
  TrendingUp,
  Inbox
} from 'lucide-react';

export default function DashboardPage() {
  const { 
    userData, 
    kpis, 
    chartData, 
    applications, 
    offers, 
    navigateTo, 
    isDemoMode, 
    toggleDemoMode 
  } = useApp();

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">
      <TopHeader 
        dateSubtitle="Samedi 21 novembre"
        title={`Bonjour ${userData.name ? userData.name.split(' ')[0] : 'Salma'}, bienvenue sur votre espace candidat !`}
      />

      <div className="p-8 space-y-8 max-w-7xl mx-auto w-full">

        {/* TOP 4 KPI CARDS */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          
          {/* KPI 1 */}
          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card transition-card hover:shadow-card-hover flex items-start justify-between">
            <div>
              <p className="text-xs font-medium text-[#657895] mb-2">Total des candidatures</p>
              <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.totalApplications}</h3>
              <p className="text-xs text-[#6655F5] font-semibold mt-2">{kpis.monthlyEvolution}</p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-[#F0EEFF] flex items-center justify-center text-[#6655F5]">
              <Layers className="w-5 h-5" />
            </div>
          </div>

          {/* KPI 2 */}
          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card transition-card hover:shadow-card-hover flex items-start justify-between">
            <div>
              <p className="text-xs font-medium text-[#657895] mb-2">Candidatures envoyées</p>
              <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.sentApplications}</h3>
              <p className="text-xs text-[#657895] font-medium mt-2">{kpis.sentRate}</p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#142F59]">
              <Send className="w-5 h-5" />
            </div>
          </div>

          {/* KPI 3 */}
          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card transition-card hover:shadow-card-hover flex items-start justify-between">
            <div>
              <p className="text-xs font-medium text-[#657895] mb-2">Réponses reçues</p>
              <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.responsesReceived}</h3>
              <p className="text-xs text-[#6655F5] font-semibold mt-2">{kpis.responseEvolution}</p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-[#F0EEFF] flex items-center justify-center text-[#6655F5]">
              <MessageSquare className="w-5 h-5" />
            </div>
          </div>

          {/* KPI 4 */}
          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card transition-card hover:shadow-card-hover flex items-start justify-between">
            <div>
              <p className="text-xs font-medium text-[#657895] mb-2">Entretiens obtenus</p>
              <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.interviewsObtained}</h3>
              <p className="text-xs text-[#657895] font-medium mt-2">{kpis.interviewTarget}</p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-[#F0EEFF] flex items-center justify-center text-[#6655F5]">
              <Calendar className="w-5 h-5" />
            </div>
          </div>

        </div>

        {/* MIDDLE SECTION: Graphique de Suivi & Profil Candidat Card */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          
          {/* Suivi des candidatures (Line Chart) */}
          <div className="lg:col-span-8 bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h3 className="text-base font-bold text-[#142746]">Suivi des candidatures</h3>
                <p className="text-xs text-[#657895]">Évolution sur les 6 derniers mois</p>
              </div>
              <button 
                onClick={() => navigateTo('history')}
                className="text-xs font-semibold text-[#142746] hover:text-[#6655F5] transition"
              >
                Voir l'historique
              </button>
            </div>

            {/* Custom SVG Line Chart matching screenshot */}
            <div className="w-full h-56 pt-2">
              <svg className="w-full h-full overflow-visible" viewBox="0 0 600 180" preserveAspectRatio="none">
                <defs>
                  <linearGradient id="candidaturesGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#142F59" stopOpacity="0.2"/>
                    <stop offset="100%" stopColor="#142F59" stopOpacity="0.0"/>
                  </linearGradient>
                </defs>

                {/* Grid Lines */}
                <line x1="40" y1="20" x2="580" y2="20" stroke="#E8EFF8" strokeWidth="1" />
                <line x1="40" y1="60" x2="580" y2="60" stroke="#E8EFF8" strokeWidth="1" />
                <line x1="40" y1="100" x2="580" y2="100" stroke="#E8EFF8" strokeWidth="1" />
                <line x1="40" y1="140" x2="580" y2="140" stroke="#E8EFF8" strokeWidth="1" />

                {/* Y Axis Numbers */}
                <text x="25" y="24" fill="#94A3B8" fontSize="11" textAnchor="end">8</text>
                <text x="25" y="64" fill="#94A3B8" fontSize="11" textAnchor="end">6</text>
                <text x="25" y="104" fill="#94A3B8" fontSize="11" textAnchor="end">4</text>
                <text x="25" y="144" fill="#94A3B8" fontSize="11" textAnchor="end">2</text>
                <text x="25" y="175" fill="#94A3B8" fontSize="11" textAnchor="end">0</text>

                {/* Dynamic Data Curves */}
                {isDemoMode ? (
                  <>
                    {/* Area under Candidatures curve */}
                    <path
                      d="M 60 110 Q 110 80 150 120 T 250 40 T 350 50 T 450 170 T 550 170 L 550 170 L 60 170 Z"
                      fill="url(#candidaturesGradient)"
                    />

                    {/* Candidatures Curve (Navy #142F59) */}
                    <path
                      d="M 60 110 Q 110 80 150 120 T 250 40 T 350 50 T 450 170 T 550 170"
                      fill="none"
                      stroke="#0E1E38"
                      strokeWidth="2.5"
                    />
                    <circle cx="250" cy="40" r="4" fill="#0E1E38" />

                    {/* Réponses Curve (Purple #6655F5) */}
                    <path
                      d="M 60 130 Q 110 145 150 125 T 250 85 T 350 75 T 450 170 T 550 170"
                      fill="none"
                      stroke="#6655F5"
                      strokeWidth="2.5"
                    />
                    <circle cx="250" cy="85" r="4" fill="#6655F5" />
                  </>
                ) : (
                  /* Flat 0 lines when in initial state */
                  <>
                    <line x1="60" y1="170" x2="550" y2="170" stroke="#0E1E38" strokeWidth="2" strokeDasharray="3 3" />
                    <line x1="60" y1="170" x2="550" y2="170" stroke="#6655F5" strokeWidth="2" />
                  </>
                )}

                {/* X Axis Months */}
                <text x="60" y="175" fill="#94A3B8" fontSize="11" textAnchor="middle">Juin</text>
                <text x="150" y="175" fill="#94A3B8" fontSize="11" textAnchor="middle">Juil.</text>
                <text x="250" y="175" fill="#94A3B8" fontSize="11" textAnchor="middle">Août</text>
                <text x="350" y="175" fill="#94A3B8" fontSize="11" textAnchor="middle">Sept.</text>
                <text x="450" y="175" fill="#94A3B8" fontSize="11" textAnchor="middle">Oct.</text>
                <text x="550" y="175" fill="#94A3B8" fontSize="11" textAnchor="middle">Nov.</text>
              </svg>
            </div>

            {/* Legend */}
            <div className="flex items-center justify-center gap-6 mt-4 pt-2 border-t border-[#D8E2F0]/60 text-xs text-[#657895]">
              <div className="flex items-center gap-2">
                <span className="w-5 h-1.5 bg-[#0E1E38] rounded-full inline-block"></span>
                <span>Candidatures</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-5 h-1.5 bg-[#6655F5] rounded-full inline-block"></span>
                <span>Réponses</span>
              </div>
            </div>
          </div>

          {/* Right Card: Profil Candidat (Dark Navy Card as in screenshot) */}
          <div className="lg:col-span-4 bg-[#0E1E38] text-white rounded-2xl p-6 shadow-xl flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-4">
                <p className="text-sm font-semibold text-[#8A9EB8]">Profil candidat</p>
                <CheckCircle2 className="w-5 h-5 text-white/80" />
              </div>

              <div className="mb-4">
                <div className="flex items-baseline gap-2">
                  <span className="text-4xl font-extrabold text-white">
                    {userData.completionPercentage || (isDemoMode ? 86 : 0)}%
                  </span>
                  <span className="text-xs text-[#8A9EB8]">de profil complété</span>
                </div>
                {/* Progress bar */}
                <div className="w-full bg-[#19365F] h-2 rounded-full mt-3 overflow-hidden">
                  <div 
                    className="bg-[#6655F5] h-full rounded-full transition-all duration-500"
                    style={{ width: `${userData.completionPercentage || (isDemoMode ? 86 : 0)}%` }}
                  ></div>
                </div>
              </div>

              {/* Step info box */}
              <div className="bg-white/10 rounded-xl p-4 mt-6 border border-white/10">
                <p className="text-xs font-bold text-white mb-1">Une dernière étape</p>
                <p className="text-xs text-[#8A9EB8] leading-relaxed">
                  Ajoutez vos certifications pour mieux cibler les offres.
                </p>
              </div>
            </div>

            <button
              onClick={() => navigateTo('profile')}
              className="mt-6 w-full py-3 bg-white hover:bg-gray-100 text-[#0E1E38] rounded-xl text-xs font-bold transition shadow-sm"
            >
              Compléter mon profil
            </button>
          </div>

        </div>

        {/* BOTTOM SECTION: Candidatures récentes & Offres pour vous */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          
          {/* Candidatures récentes (Left 8 cols) */}
          <div className="lg:col-span-8 bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h3 className="text-base font-bold text-[#142746]">Candidatures récentes</h3>
                <p className="text-xs text-[#657895]">Vos derniers suivis</p>
              </div>
              <button 
                onClick={() => navigateTo('history')}
                className="text-xs font-semibold text-[#142746] hover:text-[#6655F5] transition"
              >
                Tout voir
              </button>
            </div>

            {applications.length > 0 ? (
              <div className="space-y-3">
                {applications.slice(0, 3).map((app) => (
                  <div 
                    key={app.id} 
                    className="flex items-center justify-between p-3.5 rounded-xl border border-[#D8E2F0] hover:bg-[#F6F8FC] transition"
                  >
                    <div className="flex items-center gap-3.5">
                      <div className="w-10 h-10 rounded-xl bg-[#EAF0FF] flex items-center justify-center font-bold text-xs text-[#142F59]">
                        {app.companyInitials}
                      </div>
                      <div>
                        <h4 className="text-sm font-bold text-[#142746]">
                          {app.position} · <span className="font-semibold text-[#657895]">{app.company}</span>
                        </h4>
                        <p className="text-xs text-[#657895] mt-0.5">
                          {app.location} · envoyée le {app.date}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      <span className={`text-xs px-3 py-1 rounded-full font-semibold ${
                        app.status === 'Entretien obtenu' 
                          ? 'bg-[#6655F5] text-white' 
                          : app.status === 'En attente'
                          ? 'bg-[#E0F2FE] text-[#0284C7]'
                          : app.status === 'Refusée'
                          ? 'bg-red-100 text-red-600'
                          : 'bg-[#0E1E38] text-white'
                      }`}>
                        {app.status}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-10 px-4 border border-dashed border-[#D8E2F0] rounded-xl">
                <Inbox className="w-10 h-10 text-[#657895]/60 mx-auto mb-2" />
                <p className="text-sm font-semibold text-[#142746]">Aucune candidature enregistrée pour le moment</p>
                <p className="text-xs text-[#657895] mt-1 max-w-sm mx-auto">
                  Les données réelles seront alimentées par la base de données.
                </p>
                <button
                  onClick={toggleDemoMode}
                  className="mt-4 text-xs font-semibold px-4 py-2 bg-[#EAF0FF] text-[#6655F5] rounded-lg hover:bg-[#d8d4fd] transition"
                >
                  Afficher les données de démo
                </button>
              </div>
            )}
          </div>

          {/* Offres pour vous (Right 4 cols) */}
          <div className="lg:col-span-4 bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-5">
                <h3 className="text-base font-bold text-[#142746]">Offres pour vous</h3>
                <Zap className="w-5 h-5 text-[#6655F5]" />
              </div>

              {offers.length > 0 ? (
                <div className="space-y-4">
                  {offers.slice(0, 2).map((offer) => (
                    <div 
                      key={offer.id} 
                      className="p-3.5 rounded-xl border border-[#D8E2F0] hover:border-[#6655F5] transition flex items-center justify-between cursor-pointer"
                      onClick={() => navigateTo('offers')}
                    >
                      <div>
                        <h4 className="text-sm font-bold text-[#142746]">{offer.title}</h4>
                        <p className="text-xs text-[#657895] mt-0.5">{offer.company} · {offer.contract}</p>
                      </div>
                      <span className="text-xs font-bold px-2.5 py-1 rounded-lg bg-[#EAF0FF] text-[#6655F5]">
                        {offer.matchScore}%
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-6 border border-dashed border-[#D8E2F0] rounded-xl">
                  <p className="text-xs text-[#657895]">Aucune offre pour l'instant (en attente du scraping).</p>
                </div>
              )}
            </div>

            <button
              onClick={() => navigateTo('offers')}
              className="mt-6 w-full py-2.5 bg-[#F6F8FC] hover:bg-[#EAF0FF] text-[#142746] hover:text-[#6655F5] rounded-xl text-xs font-bold transition border border-[#D8E2F0]"
            >
              Voir les offres
            </button>
          </div>

        </div>

      </div>
    </div>
  );
}
