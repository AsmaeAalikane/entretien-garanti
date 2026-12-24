import React, { useState, useEffect } from 'react';
import { useApp } from '../context/AppContext';
import { 
  Sparkles, 
  UploadCloud, 
  Check, 
  Loader2, 
  User, 
  FileCheck, 
  Edit3, 
  ArrowRight,
  FileText
} from 'lucide-react';

export default function UploadCvPage() {
  const { 
    extractedCv, 
    uploadCv, 
    confirmAndSaveExtractedCv, 
    navigateTo,
    userData
  } = useApp();

  const [fileName, setFileName] = useState('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [isEditing, setIsEditing] = useState(false);

  // Editable local state for extracted data - initialized empty
  const [editData, setEditData] = useState({
    personal: extractedCv ? extractedCv.personal : "",
    experiences: extractedCv ? extractedCv.experiences : "",
    education: extractedCv ? extractedCv.education : "",
    skills: extractedCv ? extractedCv.skills : [],
    languages: extractedCv ? extractedCv.languages : ""
  });

  useEffect(() => {
    if (extractedCv) {
      setEditData({
        personal: extractedCv.personal || "",
        experiences: extractedCv.experiences || "",
        education: extractedCv.education || "",
        skills: extractedCv.skills || [],
        languages: extractedCv.languages || ""
      });
    }
  }, [extractedCv]);

  const handleFileChange = async (e) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      e.target.value = '';
      setFileName(file.name);
      setIsUploading(true);
      setUploadProgress(20);

      // Progression indicative pendant l'analyse côté serveur
      const interval = setInterval(() => {
        setUploadProgress((prev) => (prev >= 90 ? 90 : prev + 10));
      }, 600);
      try {
        await uploadCv(file);
      } finally {
        clearInterval(interval);
        setUploadProgress(100);
        setIsUploading(false);
      }
    }
  };

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">
      
      {/* Top Header Navbar */}
      <header className="h-20 bg-white border-b border-[#D8E2F0] px-8 flex items-center justify-between sticky top-0 z-30">
        <div 
          onClick={() => navigateTo('home')}
          className="flex items-center gap-3 cursor-pointer group"
        >
          <div className="w-10 h-10 rounded-xl bg-[#0E1E38] flex items-center justify-center text-white shadow-sm">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <span className="font-bold text-lg text-[#142746] tracking-tight">
            Entretien <span className="text-[#6655F5]">Garanti</span>
          </span>
        </div>

        <button
          onClick={() => navigateTo('profile')}
          className="flex items-center gap-2 px-4 py-2 border border-[#D8E2F0] rounded-xl text-xs font-semibold text-[#142746] hover:bg-gray-50 transition"
        >
          <User className="w-4 h-4 text-[#657895]" />
          <span>Mon profil</span>
        </button>
      </header>

      {/* Main Container */}
      <div className="p-8 max-w-7xl mx-auto w-full space-y-8">
        
        {/* Page Titles & Stepper Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              ÉTAPE 1 SUR 2
            </p>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#142746] tracking-tight">
              Importez votre CV et laissez l’IA analyser votre profil.
            </h1>
            <p className="text-sm text-[#657895] mt-1.5">
              Les informations extraites restent modifiables : vérifiez-les avant d’enregistrer votre profil.
            </p>
          </div>

          {/* Stepper Widget */}
          <div className="flex items-center gap-3 bg-white px-5 py-2.5 rounded-full border border-[#D8E2F0] shadow-sm shrink-0">
            <div className="flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-[#6655F5] text-white font-bold text-xs flex items-center justify-center">
                1
              </span>
              <span className="text-xs font-bold text-[#142746]">Analyse</span>
            </div>
            <div className="w-8 h-[1.5px] bg-[#D8E2F0]"></div>
            <div className="flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-gray-100 text-[#657895] font-bold text-xs flex items-center justify-center">
                2
              </span>
              <span className="text-xs font-medium text-[#657895]">Validation</span>
            </div>
          </div>
        </div>

        {/* 2 COLUMNS CONTENT */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          
          {/* LEFT COLUMN: Upload Card & Processing Status */}
          <div className="lg:col-span-6 space-y-6">
            
            {/* Drag & Drop Card */}
            <div className="bg-white rounded-2xl p-8 border-2 border-dashed border-[#D8E2F0] text-center flex flex-col items-center justify-center relative hover:border-[#6655F5] transition">
              
              <div className="w-16 h-16 rounded-2xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-4">
                <UploadCloud className="w-8 h-8" />
              </div>

              <h3 className="text-lg font-bold text-[#142746] mb-1">
                Glissez-déposez votre CV ici
              </h3>
              <p className="text-xs text-[#657895] mb-6">
                PDF ou DOCX · jusqu’à 10 Mo
              </p>

              {/* Hidden file input with trigger button */}
              <input 
                type="file" 
                id="cv-file-input" 
                accept=".pdf,.docx" 
                className="hidden" 
                onChange={handleFileChange}
              />
              <label
                htmlFor="cv-file-input"
                className="bg-[#142F59] hover:bg-[#19365F] text-white px-6 py-3 rounded-xl text-xs font-bold transition shadow-sm cursor-pointer"
              >
                Importer mon CV
              </label>

              {/* Progress bar — displayed only when a file has been selected */}
              {fileName ? (
                <div className="w-full max-w-sm mt-8 text-left">
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-semibold text-[#142746] truncate max-w-[200px]">{fileName}</span>
                    <span className="font-bold text-[#6655F5]">{uploadProgress}%</span>
                  </div>
                  <div className="w-full bg-[#EAF0FF] h-2 rounded-full overflow-hidden">
                    <div 
                      className="bg-[#6655F5] h-full rounded-full transition-all duration-300"
                      style={{ width: `${uploadProgress}%` }}
                    ></div>
                  </div>
                  <p className="text-[11px] text-[#657895] mt-1.5">
                    {uploadProgress < 100 ? 'Import sécurisé en cours...' : 'Importation terminée avec succès.'}
                  </p>
                </div>
              ) : (
                <p className="text-xs text-[#8A9EB8] mt-6">
                  Aucun fichier sélectionné pour le moment
                </p>
              )}

            </div>

            {/* Traitement IA en cours Card */}
            <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
              <h4 className="text-sm font-bold text-[#142746] mb-4">Traitement IA en cours</h4>

              {/* Step 1: Lecture du CV */}
              <div className="flex items-center gap-3.5">
                <div className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-xs font-semibold ${
                  uploadProgress >= 25 ? 'bg-[#6655F5] text-white' : 'border border-[#D8E2F0] text-[#8A9EB8]'
                }`}>
                  {uploadProgress >= 25 ? <Check className="w-3.5 h-3.5 stroke-[3]" /> : '1'}
                </div>
                <span className={`text-xs ${uploadProgress >= 25 ? 'font-semibold text-[#142746]' : 'font-medium text-[#657895]'}`}>
                  Lecture du CV
                </span>
              </div>

              {/* Step 2: Extraction des informations */}
              <div className="flex items-center gap-3.5">
                <div className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-xs font-semibold ${
                  uploadProgress >= 50 ? 'bg-[#6655F5] text-white' : 'border border-[#D8E2F0] text-[#8A9EB8]'
                }`}>
                  {uploadProgress >= 50 ? <Check className="w-3.5 h-3.5 stroke-[3]" /> : '2'}
                </div>
                <span className={`text-xs ${uploadProgress >= 50 ? 'font-semibold text-[#142746]' : 'font-medium text-[#657895]'}`}>
                  Extraction des informations
                </span>
              </div>

              {/* Step 3: Identification des compétences */}
              <div className="flex items-center gap-3.5">
                <div className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-xs font-semibold ${
                  uploadProgress >= 75 ? 'bg-[#6655F5] text-white' : 'border border-[#D8E2F0] text-[#8A9EB8]'
                }`}>
                  {uploadProgress >= 75 ? <Check className="w-3.5 h-3.5 stroke-[3]" /> : '3'}
                </div>
                <span className={`text-xs ${uploadProgress >= 75 ? 'font-semibold text-[#142746]' : 'font-medium text-[#657895]'}`}>
                  Identification des compétences
                </span>
              </div>

              {/* Step 4: Structuration du profil */}
              <div className="flex items-center gap-3.5">
                <div className={`w-6 h-6 rounded-full flex items-center justify-center shrink-0 text-xs font-semibold ${
                  uploadProgress >= 100 ? 'bg-[#6655F5] text-white' : 'border border-[#D8E2F0] text-[#8A9EB8]'
                }`}>
                  {uploadProgress >= 100 ? <Check className="w-3.5 h-3.5 stroke-[3]" /> : '4'}
                </div>
                <span className={`text-xs ${uploadProgress >= 100 ? 'font-semibold text-[#142746]' : 'font-medium text-[#657895]'}`}>
                  Structuration du profil
                </span>
              </div>

            </div>

          </div>

          {/* RIGHT COLUMN: Aperçu des données extraites */}
          <div className="lg:col-span-6 bg-white rounded-2xl p-8 border border-[#D8E2F0] shadow-card flex flex-col justify-between">
            <div className="space-y-6">
              
              <div className="flex items-center justify-between pb-4 border-b border-[#D8E2F0]">
                <h3 className="text-base font-bold text-[#142746]">
                  Aperçu des données extraites
                </h3>
                {Boolean(editData.personal || editData.experiences || editData.education || (editData.skills && editData.skills.length > 0)) ? (
                  <span className="text-xs font-bold px-3 py-1 rounded-full bg-[#EAF0FF] text-[#6655F5]">
                    À vérifier
                  </span>
                ) : (
                  <span className="text-xs font-medium px-3 py-1 rounded-full bg-gray-100 text-[#8A9EB8]">
                    En attente
                  </span>
                )}
              </div>

              {/* Informations personnelles */}
              <div>
                <p className="text-xs font-bold text-[#142746] mb-1">Informations personnelles</p>
                {isEditing ? (
                  <input
                    type="text"
                    value={editData.personal}
                    placeholder="Ex. Prénom Nom · Ville, Pays"
                    onChange={(e) => setEditData({ ...editData, personal: e.target.value })}
                    className="w-full text-xs p-2 rounded-lg border border-[#D8E2F0]"
                  />
                ) : (
                  editData.personal ? (
                    <p className="text-xs text-[#657895]">{editData.personal}</p>
                  ) : (
                    <p className="text-xs text-[#8A9EB8] italic">Aucune information extraite pour le moment</p>
                  )
                )}
              </div>

              {/* Expériences professionnelles */}
              <div>
                <p className="text-xs font-bold text-[#142746] mb-1">Expériences professionnelles</p>
                {isEditing ? (
                  <textarea
                    rows={2}
                    value={editData.experiences}
                    placeholder="Ex. Poste · Entreprise · Dates"
                    onChange={(e) => setEditData({ ...editData, experiences: e.target.value })}
                    className="w-full text-xs p-2 rounded-lg border border-[#D8E2F0]"
                  />
                ) : (
                  editData.experiences ? (
                    <p className="text-xs text-[#657895]">{editData.experiences}</p>
                  ) : (
                    <p className="text-xs text-[#8A9EB8] italic">Aucune expérience extraite pour le moment</p>
                  )
                )}
              </div>

              {/* Formations */}
              <div>
                <p className="text-xs font-bold text-[#142746] mb-1">Formations</p>
                {isEditing ? (
                  <input
                    type="text"
                    value={editData.education}
                    placeholder="Ex. Diplôme · École · Année"
                    onChange={(e) => setEditData({ ...editData, education: e.target.value })}
                    className="w-full text-xs p-2 rounded-lg border border-[#D8E2F0]"
                  />
                ) : (
                  editData.education ? (
                    <p className="text-xs text-[#657895]">{editData.education}</p>
                  ) : (
                    <p className="text-xs text-[#8A9EB8] italic">Aucune formation extraite pour le moment</p>
                  )
                )}
              </div>

              {/* Compétences techniques */}
              <div>
                <p className="text-xs font-bold text-[#142746] mb-2">Compétences techniques</p>
                {editData.skills && editData.skills.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {editData.skills.map((skill, idx) => (
                      <span 
                        key={idx}
                        className="px-3 py-1 rounded-full text-xs font-semibold bg-[#EAF0FF] text-[#142F59]"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#8A9EB8] italic">Aucune compétence extraite pour le moment</p>
                )}
              </div>

              {/* Langues et certifications */}
              <div>
                <p className="text-xs font-bold text-[#142746] mb-1">Langues et certifications</p>
                {isEditing ? (
                  <input
                    type="text"
                    value={editData.languages}
                    placeholder="Ex. Langues parlées, certifications"
                    onChange={(e) => setEditData({ ...editData, languages: e.target.value })}
                    className="w-full text-xs p-2 rounded-lg border border-[#D8E2F0]"
                  />
                ) : (
                  editData.languages ? (
                    <p className="text-xs text-[#657895]">{editData.languages}</p>
                  ) : (
                    <p className="text-xs text-[#8A9EB8] italic">Aucune certification extraite pour le moment</p>
                  )
                )}
              </div>

            </div>

            {/* Bottom Actions */}
            <div className="flex items-center gap-4 pt-8 mt-6 border-t border-[#D8E2F0]">
              <button
                type="button"
                onClick={() => setIsEditing(!isEditing)}
                className="flex-1 py-3 px-4 rounded-xl border border-[#D8E2F0] text-xs font-bold text-[#142746] hover:bg-gray-50 transition"
              >
                {isEditing ? 'Valider texte' : 'Modifier'}
              </button>

              <button
                type="button"
                onClick={confirmAndSaveExtractedCv}
                className="flex-1 py-3 px-4 rounded-xl bg-[#142F59] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm"
              >
                Confirmer et enregistrer
              </button>
            </div>

          </div>

        </div>

      </div>

    </div>
  );
}
