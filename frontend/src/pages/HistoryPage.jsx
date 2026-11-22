import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { 
  Download, 
  Search, 
  Calendar, 
  ChevronDown, 
  CheckCircle2, 
  FileText, 
  ArrowRight,
  Inbox,
  Filter
} from 'lucide-react';

export default function HistoryPage() {
  const { 
    applications, 
    kpis, 
    userData, 
    navigateTo, 
    isDemoMode, 
    toggleDemoMode,
    showNotification 
  } = useApp();

  const [activeTab, setActiveTab] = useState('Toutes');
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCompany, setSelectedCompany] = useState('Toutes les entreprises');

  const tabs = ['Toutes', 'Envoyée', 'En attente', 'Réponse reçue', 'Entretien obtenu', 'Refusée'];

  const filteredApps = applications.filter(app => {
    if (activeTab !== 'Toutes' && app.status !== activeTab) {
      return false;
    }
    if (searchTerm && !app.position.toLowerCase().includes(searchTerm.toLowerCase()) && !app.company.toLowerCase().includes(searchTerm.toLowerCase())) {
      return false;
    }
    if (selectedCompany !== 'Toutes les entreprises' && app.company !== selectedCompany) {
      return false;
    }
    return true;
  });

  const exportCsv = () => {
    if (applications.length === 0) {
      showNotification("Aucune donnée de candidature à exporter pour l'instant.", "warning");
      return;
    }
    const headers = "Entreprise,Poste,Date,Matching,Statut\n";
    const rows = applications.map(a => `"${a.company}","${a.position}","${a.date}","${a.matchScore}%","${a.status}"`).join("\n");
    const blob = new Blob([headers + rows], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.setAttribute("href", url);
    link.setAttribute("download", "historique_candidatures_entretien_garanti.csv");
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    showNotification("Historique exporté avec succès en CSV !", "success");
  };

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">
      
      {/* Top Header Navbar matching screenshot */}
      <header className="h-20 bg-white border-b border-[#D8E2F0] px-8 flex items-center justify-between sticky top-0 z-30">
        <div 
          onClick={() => navigateTo('home')}
          className="flex items-center gap-3 cursor-pointer group"
        >
          <div className="w-10 h-10 rounded-xl bg-[#0E1E38] flex items-center justify-center text-white shadow-sm">
            <span className="font-extrabold text-sm">EG</span>
          </div>
          <span className="font-bold text-base text-[#142746]">Entretien Garanti</span>
        </div>

        {/* Center Nav Links as seen in screenshot */}
        <nav className="hidden md:flex items-center gap-8 text-xs font-semibold text-[#657895]">
          <button onClick={() => navigateTo('dashboard')} className="hover:text-[#142746] transition">Tableau de bord</button>
          <button onClick={() => navigateTo('offers')} className="hover:text-[#142746] transition">Offres recommandées</button>
          <button onClick={() => navigateTo('history')} className="text-[#142746] font-bold border-b-2 border-[#142746] pb-1">Historique</button>
          <button onClick={() => navigateTo('documents')} className="hover:text-[#142746] transition">Documents</button>
        </nav>

        {/* Right Avatar */}
        <img
          src={userData.avatar || "/assets/salma_avatar.png"}
          alt="Avatar"
          className="w-10 h-10 rounded-full object-cover border border-[#D8E2F0] cursor-pointer"
          onClick={() => navigateTo('profile')}
          onError={(e) => {
            e.target.onerror = null;
            e.target.src = "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150&auto=format&fit=crop&q=80";
          }}
        />
      </header>

      {/* Main Container */}
      <div className="p-8 max-w-7xl mx-auto w-full space-y-8">
        
        {/* Header Title & Exporter l'historique button */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              SUIVI DES CANDIDATURES
            </p>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#142746] tracking-tight">
              Historique des candidatures
            </h1>
            <p className="text-sm text-[#657895] mt-1">
              Retrouvez et suivez toutes vos candidatures au même endroit.
            </p>
          </div>

          <button
            onClick={exportCsv}
            className="flex items-center gap-2 px-5 py-3 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm self-start sm:self-auto shrink-0"
          >
            <Download className="w-4 h-4" />
            <span>Exporter l'historique</span>
          </button>
        </div>

        {/* 4 KPI Cards matching screenshot */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          
          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <p className="text-xs font-medium text-[#657895] mb-2">Total des candidatures</p>
            <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.totalApplications}</h3>
            <p className="text-xs text-[#657895] font-semibold mt-2">{kpis.monthlyEvolution}</p>
          </div>

          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <p className="text-xs font-medium text-[#657895] mb-2">Candidatures envoyées</p>
            <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.sentApplications}</h3>
            <p className="text-xs text-[#657895] font-semibold mt-2">{kpis.sentRate}</p>
          </div>

          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <p className="text-xs font-medium text-[#657895] mb-2">Entretiens obtenus</p>
            <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.interviewsObtained}</h3>
            <p className="text-xs text-[#657895] font-semibold mt-2">{kpis.interviewRate || "Taux de 13%"}</p>
          </div>

          <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <p className="text-xs font-medium text-[#657895] mb-2">Candidatures refusées</p>
            <h3 className="text-3xl font-extrabold text-[#142746] tracking-tight">{kpis.refusedApplications}</h3>
            <p className="text-xs text-[#657895] font-semibold mt-2">{kpis.refusedNote || "À analyser pour progresser"}</p>
          </div>

        </div>

        {/* Filters and Tabs */}
        <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-5">
          
          {/* Inputs Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            
            {/* Search */}
            <div className="relative">
              <Search className="w-4 h-4 text-[#657895] absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Rechercher un poste"
                className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
              />
            </div>

            {/* Entreprises */}
            <div>
              <select
                value={selectedCompany}
                onChange={(e) => setSelectedCompany(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white"
              >
                <option>Toutes les entreprises</option>
                <option>Capgemini</option>
                <option>Orange Maroc</option>
                <option>Deloitte</option>
                <option>IBM</option>
              </select>
            </div>

            {/* Dates */}
            <div className="relative">
              <input
                type="text"
                readOnly
                value="Toutes les dates"
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] text-xs text-[#142746] bg-white cursor-pointer"
              />
              <Calendar className="w-4 h-4 text-[#657895] absolute right-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>

            {/* Score */}
            <div>
              <select className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746] bg-white">
                <option>Score de matching</option>
                <option>Plus de 90%</option>
                <option>Plus de 80%</option>
              </select>
            </div>

          </div>

          {/* Status Tabs matching screenshot */}
          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#D8E2F0]/60">
            {tabs.map((tab) => {
              const isActive = activeTab === tab;
              return (
                <button
                  key={tab}
                  onClick={() => setActiveTab(tab)}
                  className={`px-4 py-2 rounded-xl text-xs font-semibold transition ${
                    isActive 
                      ? 'bg-[#0E1E38] text-white shadow-sm' 
                      : 'bg-[#F6F8FC] text-[#657895] hover:bg-gray-200'
                  }`}
                >
                  {tab}
                </button>
              );
            })}
          </div>

        </div>

        {/* Main Applications Table */}
        <div className="bg-white rounded-2xl border border-[#D8E2F0] shadow-card overflow-hidden">
          {filteredApps.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-[#D8E2F0] bg-[#F6F8FC]/60 text-[#657895] font-bold uppercase tracking-wider">
                    <th className="py-4 px-6">Entreprise</th>
                    <th className="py-4 px-6">Poste recherché</th>
                    <th className="py-4 px-6">Date</th>
                    <th className="py-4 px-6">Matching IA</th>
                    <th className="py-4 px-6">Statut</th>
                    <th className="py-4 px-6 text-right"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#D8E2F0]">
                  {filteredApps.map((app) => (
                    <tr key={app.id} className="hover:bg-[#F6F8FC]/50 transition">
                      
                      {/* Entreprise */}
                      <td className="py-4 px-6">
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-xl bg-[#EAF0FF] flex items-center justify-center font-bold text-xs text-[#142F59] shrink-0">
                            {app.companyInitials}
                          </div>
                          <div>
                            <p className="font-bold text-[#142746]">{app.company}</p>
                            <p className="text-[11px] text-[#657895]">{app.location}</p>
                          </div>
                        </div>
                      </td>

                      {/* Poste */}
                      <td className="py-4 px-6 font-semibold text-[#142746]">
                        {app.position}
                      </td>

                      {/* Date */}
                      <td className="py-4 px-6 text-[#657895]">
                        {app.date}
                      </td>

                      {/* Matching IA */}
                      <td className="py-4 px-6 font-bold text-[#6655F5]">
                        {app.matchScore}%
                      </td>

                      {/* Statut Badge */}
                      <td className="py-4 px-6">
                        <span className={`px-3 py-1 rounded-full text-[11px] font-semibold inline-block ${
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
                      </td>

                      {/* Actions */}
                      <td className="py-4 px-6 text-right">
                        <button 
                          onClick={() => navigateTo('documents')}
                          className="font-semibold text-[#142746] hover:text-[#6655F5] transition"
                        >
                          Voir les détails
                        </button>
                      </td>

                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-12 text-center">
              <Inbox className="w-12 h-12 text-[#657895]/50 mx-auto mb-3" />
              <h3 className="text-base font-bold text-[#142746]">Aucune candidature dans l'historique</h3>
              <p className="text-xs text-[#657895] mt-1 max-w-sm mx-auto">
                Cette table sera remplie automatiquement à mesure que les candidatures sont enregistrées en base de données.
              </p>
              <button
                onClick={toggleDemoMode}
                className="mt-4 text-xs font-semibold px-4 py-2 bg-[#EAF0FF] text-[#6655F5] rounded-lg hover:bg-[#d8d4fd] transition"
              >
                Afficher l'historique de démo (Screenshots)
              </button>
            </div>
          )}
        </div>

        {/* BOTTOM SECTION: Parcours de candidature & Besoin de vos documents Card */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-stretch">
          
          {/* Parcours de candidature (Left 8 cols) */}
          <div className="lg:col-span-8 bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card">
            <h3 className="text-base font-bold text-[#142746]">
              Parcours de candidature · Capgemini
            </h3>
            <p className="text-xs text-[#657895] mb-6">
              Data Analyst · candidature du 18 novembre 2026
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              
              {/* Step 1 */}
              <div className="bg-[#F6F8FC] rounded-xl p-4 border border-[#D8E2F0]">
                <div className="flex items-center gap-2 text-xs font-bold text-[#142746] mb-1">
                  <CheckCircle2 className="w-4 h-4 text-[#6655F5]" />
                  <span>Offre détectée</span>
                </div>
                <p className="text-[11px] text-[#657895]">17 nov. · 09:12</p>
              </div>

              {/* Step 2 */}
              <div className="bg-[#F6F8FC] rounded-xl p-4 border border-[#D8E2F0]">
                <div className="flex items-center gap-2 text-xs font-bold text-[#142746] mb-1">
                  <CheckCircle2 className="w-4 h-4 text-[#6655F5]" />
                  <span>Candidature envoyée</span>
                </div>
                <p className="text-[11px] text-[#657895]">18 nov. · 10:45</p>
              </div>

              {/* Step 3 */}
              <div className="bg-[#EAF0FF] rounded-xl p-4 border border-[#D8D4FD]">
                <div className="flex items-center gap-2 text-xs font-bold text-[#6655F5] mb-1">
                  <Calendar className="w-4 h-4 text-[#6655F5]" />
                  <span>Entretien obtenu</span>
                </div>
                <p className="text-[11px] text-[#6655F5] font-semibold">20 nov. · 14:30</p>
              </div>

            </div>
          </div>

          {/* Right Card: Besoin de vos documents ? (Dark Navy Card) */}
          <div className="lg:col-span-4 bg-[#0E1E38] text-white rounded-2xl p-6 shadow-xl flex flex-col justify-between">
            <div>
              <h3 className="text-base font-bold text-white mb-2">
                Besoin de vos documents ?
              </h3>
              <p className="text-xs text-[#8A9EB8] leading-relaxed">
                Consultez le CV et la lettre utilisés pour chaque candidature avant tout envoi.
              </p>
            </div>

            <button
              onClick={() => navigateTo('documents')}
              className="mt-6 w-full py-3 bg-white hover:bg-gray-100 text-[#0E1E38] rounded-xl text-xs font-bold transition shadow-sm"
            >
              Consulter les documents
            </button>
          </div>

        </div>

      </div>

    </div>
  );
}
