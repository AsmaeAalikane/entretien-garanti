import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { apiService } from '../services/apiService';
import { 
  FileText, 
  Sparkles, 
  Eye, 
  Download, 
  ArrowLeft, 
  Plus, 
  RotateCcw,
  CheckCircle2,
  FileDown
} from 'lucide-react';

export default function DocumentsPage() {
  const { 
    documents, 
    selectedDocument, 
    setSelectedDocument, 
    updateDocumentContent, 
    navigateTo, 
    userData,
    token,
    isDemoMode,
    toggleDemoMode,
    showNotification 
  } = useApp();

  const currentDoc = selectedDocument || (documents.length > 0 ? documents[0] : null);
  const [editText, setEditText] = useState(currentDoc ? currentDoc.content : '');
  const [exportEnCours, setExportEnCours] = useState(false);

  // Keep editText in sync when currentDoc changes
  React.useEffect(() => {
    if (currentDoc) {
      setEditText(currentDoc.content);
    }
  }, [currentDoc]);

  const handleSave = () => {
    if (currentDoc) {
      updateDocumentContent(currentDoc.id, editText);
    }
  };

  const handleReset = () => {
    if (currentDoc) {
      setEditText(currentDoc.content);
      showNotification("Texte réinitialisé.", "info");
    }
  };

  const downloadFile = async (format) => {
    if (!currentDoc) {
      showNotification("Aucun document sélectionné.", "warning");
      return;
    }
    setExportEnCours(true);
    try {
      const { blob, filename } = await apiService.exportDocument(
        {
          contenu: editText || currentDoc.content,
          titre: `${currentDoc.title}_${currentDoc.company || 'Candidature'}`,
          format
        },
        token
      );
      const url = URL.createObjectURL(blob);
      const element = document.createElement("a");
      element.href = url;
      element.download = filename;
      document.body.appendChild(element);
      element.click();
      document.body.removeChild(element);
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      showNotification(`Téléchargement de ${filename} prêt !`, "success");
    } catch (error) {
      showNotification(error.message || "L'export du document a échoué.", "warning");
    } finally {
      setExportEnCours(false);
    }
  };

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
          <span className="font-bold text-base text-[#142746]">Entretien Garanti</span>
        </div>

        <div className="flex items-center gap-4">
          <button
            onClick={() => navigateTo('history')}
            className="flex items-center gap-2 text-xs font-semibold text-[#657895] hover:text-[#142746] transition"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Historique</span>
          </button>
          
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
        </div>
      </header>

      {/* Main Container */}
      <div className="p-8 max-w-7xl mx-auto w-full space-y-8 flex-1">
        
        {/* Title and Top Action */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              ESPACE DE RÉVISION
            </p>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#142746] tracking-tight">
              Mes documents générés
            </h1>
            <p className="text-sm text-[#657895] mt-1">
              Relisez, modifiez et approuvez vos documents avant de les utiliser.
            </p>
          </div>

          <button
            onClick={() => navigateTo('offers')}
            className="flex items-center gap-2 px-5 py-3 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm self-start sm:self-auto shrink-0"
          >
            <Plus className="w-4 h-4" />
            <span>Préparer une candidature</span>
          </button>
        </div>

        {/* 3-Column Layout matching screenshot */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          
          {/* COLUMN 1: Bibliothèque (Left 3 cols) */}
          <div className="lg:col-span-3 bg-white rounded-2xl p-5 border border-[#D8E2F0] shadow-card space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-[#D8E2F0]">
              <h3 className="text-sm font-bold text-[#142746]">Bibliothèque</h3>
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-[#EAF0FF] text-[#6655F5]">
                {documents.length} documents
              </span>
            </div>

            {documents.length > 0 ? (
              <div className="space-y-2.5">
                {documents.map((doc) => {
                  const isSelected = currentDoc && currentDoc.id === doc.id;
                  return (
                    <div
                      key={doc.id}
                      onClick={() => setSelectedDocument(doc)}
                      className={`p-3.5 rounded-xl border transition-all cursor-pointer ${
                        isSelected 
                          ? 'bg-[#EAF0FF] border-[#D8D4FD] ring-1 ring-[#6655F5]/30' 
                          : 'border-[#D8E2F0] hover:bg-gray-50'
                      }`}
                    >
                      <div className="flex items-start gap-3">
                        <FileText className={`w-5 h-5 shrink-0 mt-0.5 ${isSelected ? 'text-[#6655F5]' : 'text-[#657895]'}`} />
                        <div className="min-w-0">
                          <p className="text-xs font-bold text-[#142746] truncate">{doc.title}</p>
                          <p className="text-[11px] text-[#657895] truncate">
                            {doc.company} {doc.position ? `· ${doc.position}` : ''}
                          </p>
                          <p className="text-[10px] text-[#94A3B8] mt-1">{doc.date}</p>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="text-center py-8">
                <p className="text-xs text-[#657895]">Aucun document généré pour l'instant.</p>
                <button
                  onClick={toggleDemoMode}
                  className="mt-3 text-[11px] font-semibold text-[#6655F5] underline"
                >
                  Charger documents démo
                </button>
              </div>
            )}
          </div>

          {/* COLUMN 2: Document Preview (Center 5 cols) */}
          <div className="lg:col-span-5 bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card flex flex-col justify-between">
            {currentDoc ? (
              <div className="space-y-4">
                
                {/* Header preview */}
                <div className="flex items-center justify-between pb-3 border-b border-[#D8E2F0]">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-bold text-[#142746]">
                        {currentDoc.title} personnalisée
                      </h3>
                      {currentDoc.badge && (
                        <span className="w-5 h-5 rounded-full bg-[#6655F5] text-white text-[10px] font-extrabold flex items-center justify-center">
                          {currentDoc.badge}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-[#657895] mt-0.5">
                      {currentDoc.company} · {currentDoc.position} · créée le {currentDoc.fullDate}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 text-[#657895]">
                    <button 
                      onClick={() => showNotification("Aperçu plein écran disponible.", "info")}
                      className="p-1.5 hover:text-[#142746] rounded-lg hover:bg-gray-100 transition"
                      title="Aperçu"
                    >
                      <Eye className="w-4 h-4" />
                    </button>
                    <button 
                      onClick={() => downloadFile('pdf')}
                      disabled={exportEnCours}
                      className="p-1.5 hover:text-[#142746] rounded-lg hover:bg-gray-100 transition"
                      title="Télécharger"
                    >
                      <Download className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <p className="text-[11px] font-bold uppercase tracking-wider text-[#94A3B8]">
                  APERÇU DOCUMENT
                </p>

                {/* White letter sheet preview card matching screenshot */}
                <div className="bg-[#FAFBFD] border border-[#D8E2F0] rounded-xl p-6 text-xs text-[#142746] shadow-inner space-y-4 font-serif leading-relaxed">
                  
                  {/* Candidate letterhead */}
                  <div className="flex justify-between items-start border-b border-[#D8E2F0]/80 pb-3 font-sans">
                    <div>
                      <p className="font-bold text-[#142746] text-sm">{userData.name || 'Salma El Mansouri'}</p>
                      <p className="text-[11px] text-[#657895]">{userData.title || 'Data Analyst Junior'}</p>
                    </div>
                    <div className="text-right text-[11px] text-[#657895]">
                      <p>{userData.location || 'Casablanca, Maroc'}</p>
                      <p>{userData.email || 'salma.elmansouri@email.ma'}</p>
                    </div>
                  </div>

                  {/* Body preview */}
                  <div className="whitespace-pre-wrap font-sans text-xs text-[#142746]">
                    {editText || currentDoc.content}
                  </div>

                </div>

              </div>
            ) : (
              <div className="text-center py-16">
                <FileText className="w-12 h-12 text-[#657895]/40 mx-auto mb-3" />
                <p className="text-xs text-[#657895]">Sélectionnez un document pour afficher son aperçu.</p>
              </div>
            )}
          </div>

          {/* COLUMN 3: Modifier le texte Editor (Right 4 cols) */}
          <div className="lg:col-span-4 bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-[#D8E2F0]">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#142746]">
                MODIFIER LE TEXTE
              </h3>
              <button
                onClick={handleReset}
                className="text-xs font-semibold text-[#657895] hover:text-[#6655F5] transition flex items-center gap-1"
              >
                <RotateCcw className="w-3 h-3" />
                <span>Réinitialiser</span>
              </button>
            </div>

            {/* Textarea editor */}
            <textarea
              rows={12}
              value={editText}
              onChange={(e) => setEditText(e.target.value)}
              placeholder="Le texte du document généré s'affichera ici pour relecture et modification..."
              className="w-full text-xs p-3.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-[#142746] leading-relaxed resize-none font-sans"
            />

            {/* AI verification callout matching screenshot */}
            <div className="p-3.5 rounded-xl bg-[#F0EEFF] border border-[#D8D4FD] space-y-1">
              <div className="flex items-center gap-2 text-xs font-bold text-[#6655F5]">
                <Sparkles className="w-4 h-4 shrink-0" />
                <span>Généré avec votre profil vérifié</span>
              </div>
              <p className="text-[11px] text-[#657895] leading-relaxed pl-6">
                Le contenu se base uniquement sur les expériences et compétences renseignées dans votre profil.
              </p>
            </div>

            {/* Editor Actions */}
            <div className="space-y-2 pt-2">
              <button
                onClick={handleSave}
                className="w-full py-3 bg-[#0E1E38] hover:bg-[#19365F] text-white rounded-xl text-xs font-bold transition shadow-sm"
              >
                Enregistrer les modifications
              </button>
              <button
                onClick={handleReset}
                className="w-full py-2.5 bg-white border border-[#D8E2F0] hover:bg-gray-50 text-[#142746] rounded-xl text-xs font-semibold transition"
              >
                Annuler
              </button>
            </div>

          </div>

        </div>

        {/* BOTTOM VALIDATION CARD - Dark Navy Banner matching screenshot */}
        <div className="bg-[#0E1E38] text-white rounded-2xl p-6 shadow-xl flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div>
            <h3 className="text-base font-bold text-white mb-1">
              Votre validation est essentielle
            </h3>
            <p className="text-xs text-[#8A9EB8]">
              Relisez chaque document et approuvez-le avant de l'utiliser pour une candidature.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <button
              onClick={() => downloadFile('pdf')}
              disabled={exportEnCours}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-white hover:bg-gray-100 text-[#0E1E38] text-xs font-bold transition shadow-sm"
            >
              <Download className="w-4 h-4" />
              <span>Télécharger en PDF</span>
            </button>

            <button
              onClick={() => downloadFile('docx')}
              disabled={exportEnCours}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl border border-white/40 hover:bg-white/10 text-white text-xs font-bold transition"
            >
              <FileDown className="w-4 h-4" />
              <span>Télécharger en Word</span>
            </button>
          </div>
        </div>

      </div>

    </div>
  );
}
