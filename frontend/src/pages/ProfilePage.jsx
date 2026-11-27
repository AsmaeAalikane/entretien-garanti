import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import TopHeader from '../components/TopHeader';
import { 
  User, 
  Edit3, 
  Plus, 
  Trash2, 
  Check, 
  MapPin, 
  Mail, 
  Phone, 
  Briefcase, 
  GraduationCap 
} from 'lucide-react';

export default function ProfilePage() {
  const { userData, updateProfile, isDemoMode, toggleDemoMode } = useApp();

  const [formData, setFormData] = useState({
    name: userData.name || '',
    email: userData.email || '',
    phone: userData.phone || '',
    location: userData.location || '',
    title: userData.title || '',
    bio: userData.bio || '',
    objective: userData.objective || '',
    skills: userData.skills || [],
    experiences: userData.experiences || [],
    preferences: userData.preferences || {
      contract: '',
      location: '',
      mode: ''
    }
  });

  // Synchroniser avec les données réelles de l'utilisateur authentifié
  React.useEffect(() => {
    setFormData(prev => ({
      ...prev,
      name: userData.name || prev.name,
      email: userData.email || prev.email,
    }));
  }, [userData.name, userData.email]);

  const [newSkill, setNewSkill] = useState('');
  const [showAddExp, setShowAddExp] = useState(false);
  const [newExp, setNewExp] = useState({
    title: '',
    company: '',
    period: '',
    location: '',
    description: ''
  });

  const handleSave = (e) => {
    if (e) e.preventDefault();
    updateProfile(formData);
  };

  const addSkill = () => {
    if (newSkill.trim() && !formData.skills.includes(newSkill.trim())) {
      setFormData({
        ...formData,
        skills: [...formData.skills, newSkill.trim()]
      });
      setNewSkill('');
    }
  };

  const removeSkill = (skillToRemove) => {
    setFormData({
      ...formData,
      skills: formData.skills.filter(s => s !== skillToRemove)
    });
  };

  const addExperience = () => {
    if (newExp.title && newExp.company) {
      setFormData({
        ...formData,
        experiences: [
          ...formData.experiences,
          { id: Date.now(), ...newExp }
        ]
      });
      setNewExp({ title: '', company: '', period: '', location: '', description: '' });
      setShowAddExp(false);
    }
  };

  const removeExperience = (id) => {
    setFormData({
      ...formData,
      experiences: formData.experiences.filter(exp => exp.id !== id)
    });
  };

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">
      <TopHeader 
        breadcrumb="Espace candidat / Profil"
        title="Mon profil"
      />

      <div className="p-8 max-w-7xl mx-auto w-full space-y-8">
        
        {/* Top Profile Card matching screenshot */}
        <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card flex flex-col sm:flex-row sm:items-center justify-between gap-6">
          <div className="flex items-center gap-4">
            <img 
              src={userData.avatar || "/assets/salma_avatar.png"} 
              alt={formData.name || "Candidat"} 
              className="w-16 h-16 rounded-full object-cover border border-[#D8E2F0]"
              onError={(e) => {
                e.target.onerror = null;
                e.target.src = "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150&auto=format&fit=crop&q=80";
              }}
            />
            <div>
              <h2 className="text-xl font-bold text-[#142746]">
                {formData.name || (isDemoMode ? "Salma El Mansouri" : "Votre nom complet")}
              </h2>
              <p className="text-xs text-[#657895] mt-0.5">
                {formData.title || (isDemoMode ? "Data Analyst Junior" : "Titre professionnel")} · {formData.location || (isDemoMode ? "Casablanca, Maroc" : "Ville, Pays")}
              </p>
            </div>
          </div>

          <div className="w-full sm:w-64">
            <div className="flex items-center justify-between text-xs mb-1.5">
              <span className="font-semibold text-[#657895]">Profil complété</span>
              <span className="font-bold text-[#6655F5]">
                {userData.completionPercentage || (isDemoMode ? 82 : 0)}%
              </span>
            </div>
            <div className="w-full bg-[#EAF0FF] h-2 rounded-full overflow-hidden">
              <div 
                className="bg-[#6655F5] h-full rounded-full transition-all duration-500"
                style={{ width: `${userData.completionPercentage || (isDemoMode ? 82 : 0)}%` }}
              ></div>
            </div>
          </div>
        </div>

        {/* Form and Details Grid */}
        <form onSubmit={handleSave} className="space-y-8">
          
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            
            {/* LEFT COLUMN: Informations personnelles & Parcours professionnel (7 cols) */}
            <div className="lg:col-span-7 space-y-6">
              
              {/* Card 1: Informations personnelles */}
              <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-5">
                <div className="flex items-center justify-between pb-3 border-b border-[#D8E2F0]">
                  <h3 className="text-base font-bold text-[#142746]">
                    Informations personnelles
                  </h3>
                  <button
                    type="button"
                    onClick={handleSave}
                    className="flex items-center gap-1.5 text-xs font-semibold text-[#142746] hover:text-[#6655F5] transition"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                    <span>Modifier</span>
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {/* Nom complet */}
                  <div>
                    <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                      Nom complet
                    </label>
                    <input
                      type="text"
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                      placeholder="Ex. Salma El Mansouri"
                      className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                    />
                  </div>

                  {/* Email */}
                  <div>
                    <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                      Email
                    </label>
                    <input
                      type="email"
                      value={formData.email}
                      onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                      placeholder="salma.elmansouri@email.ma"
                      className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                    />
                  </div>

                  {/* Téléphone */}
                  <div>
                    <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                      Téléphone
                    </label>
                    <input
                      type="text"
                      value={formData.phone}
                      onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                      placeholder="+212 6 45 78 21 09"
                      className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                    />
                  </div>

                  {/* Ville et pays */}
                  <div>
                    <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                      Ville et pays
                    </label>
                    <input
                      type="text"
                      value={formData.location}
                      onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                      placeholder="Casablanca, Maroc"
                      className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                    />
                  </div>
                </div>

                {/* Titre professionnel */}
                <div>
                  <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                    Titre professionnel
                  </label>
                  <input
                    type="text"
                    value={formData.title}
                    onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                    placeholder="Data Analyst Junior"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                  />
                </div>
              </div>

              {/* Card 2: Parcours professionnel */}
              <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-5">
                <div className="flex items-center justify-between pb-3 border-b border-[#D8E2F0]">
                  <h3 className="text-base font-bold text-[#142746]">
                    Parcours professionnel
                  </h3>
                  <button
                    type="button"
                    onClick={() => setShowAddExp(!showAddExp)}
                    className="flex items-center gap-1.5 text-xs font-semibold text-[#142746] hover:text-[#6655F5] transition"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Ajouter</span>
                  </button>
                </div>

                {/* Add Experience inline Form */}
                {showAddExp && (
                  <div className="p-4 rounded-xl bg-[#F6F8FC] border border-[#D8E2F0] space-y-3 text-xs">
                    <p className="font-bold text-[#142746]">Nouvelle expérience</p>
                    <div className="grid grid-cols-2 gap-3">
                      <input
                        type="text"
                        placeholder="Intitulé du poste"
                        value={newExp.title}
                        onChange={(e) => setNewExp({ ...newExp, title: e.target.value })}
                        className="p-2 rounded-lg border border-[#D8E2F0]"
                      />
                      <input
                        type="text"
                        placeholder="Entreprise"
                        value={newExp.company}
                        onChange={(e) => setNewExp({ ...newExp, company: e.target.value })}
                        className="p-2 rounded-lg border border-[#D8E2F0]"
                      />
                      <input
                        type="text"
                        placeholder="Période (ex: 2023 - 2024)"
                        value={newExp.period}
                        onChange={(e) => setNewExp({ ...newExp, period: e.target.value })}
                        className="p-2 rounded-lg border border-[#D8E2F0]"
                      />
                      <input
                        type="text"
                        placeholder="Ville"
                        value={newExp.location}
                        onChange={(e) => setNewExp({ ...newExp, location: e.target.value })}
                        className="p-2 rounded-lg border border-[#D8E2F0]"
                      />
                    </div>
                    <textarea
                      placeholder="Description des missions..."
                      rows={2}
                      value={newExp.description}
                      onChange={(e) => setNewExp({ ...newExp, description: e.target.value })}
                      className="w-full p-2 rounded-lg border border-[#D8E2F0]"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={addExperience}
                        className="px-3 py-1.5 bg-[#0E1E38] text-white rounded-lg font-bold"
                      >
                        Enregistrer
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowAddExp(false)}
                        className="px-3 py-1.5 bg-gray-200 text-gray-700 rounded-lg"
                      >
                        Annuler
                      </button>
                    </div>
                  </div>
                )}

                {/* Timeline list matching screenshot */}
                <div className="space-y-5">
                  {formData.experiences.length > 0 ? (
                    formData.experiences.map((exp) => (
                      <div key={exp.id} className="relative pl-4 border-l-2 border-[#142F59] space-y-1">
                        <div className="flex items-center justify-between">
                          <h4 className="text-xs font-bold text-[#142746]">
                            {exp.title} · <span className="font-semibold text-[#657895]">{exp.company}</span>
                          </h4>
                          <button
                            type="button"
                            onClick={() => removeExperience(exp.id)}
                            className="text-gray-400 hover:text-red-500"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                        <p className="text-[11px] text-[#657895]">
                          {exp.period} {exp.location ? `· ${exp.location}` : ''}
                        </p>
                        {exp.description && (
                          <p className="text-xs text-[#657895] leading-relaxed pt-1">
                            {exp.description}
                          </p>
                        )}
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-[#657895] italic">Aucune expérience renseignée pour le moment.</p>
                  )}
                </div>
              </div>

            </div>

            {/* RIGHT COLUMN: À propos de moi & Compétences (5 cols) */}
            <div className="lg:col-span-5 space-y-6">
              
              {/* Card 1: À propos de moi */}
              <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
                <h3 className="text-base font-bold text-[#142746]">
                  À propos de moi
                </h3>

                <textarea
                  rows={4}
                  value={formData.bio}
                  onChange={(e) => setFormData({ ...formData, bio: e.target.value })}
                  placeholder="Analyste junior orientée données, curieuse et rigoureuse, je souhaite contribuer à des projets à impact avec Python, SQL et la visualisation."
                  className="w-full p-3.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] text-xs text-[#142746] leading-relaxed resize-none"
                />

                <div className="pt-2">
                  <label className="block text-xs font-bold text-[#142746] mb-1">
                    Objectif professionnel
                  </label>
                  <input
                    type="text"
                    value={formData.objective}
                    onChange={(e) => setFormData({ ...formData, objective: e.target.value })}
                    placeholder="Évoluer vers un poste de Data Analyst ou BI Analyst."
                    className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] outline-none text-xs text-[#142746]"
                  />
                </div>
              </div>

              {/* Card 2: Compétences */}
              <div className="bg-white rounded-2xl p-6 border border-[#D8E2F0] shadow-card space-y-4">
                <h3 className="text-base font-bold text-[#142746]">
                  Compétences
                </h3>

                {/* Tags matching screenshot */}
                <div className="flex flex-wrap gap-2">
                  {formData.skills.map((skill, idx) => (
                    <span
                      key={idx}
                      className="px-3 py-1 rounded-full text-xs font-semibold bg-[#EAF0FF] text-[#142F59] flex items-center gap-1.5"
                    >
                      <span>{skill}</span>
                      <button
                        type="button"
                        onClick={() => removeSkill(skill)}
                        className="text-[#657895] hover:text-red-500 font-bold"
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>

                {/* Add new skill inline */}
                <div className="flex gap-2 pt-1">
                  <input
                    type="text"
                    placeholder="Ajouter une compétence (ex: Spark, Docker)"
                    value={newSkill}
                    onChange={(e) => setNewSkill(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addSkill(); } }}
                    className="flex-1 px-3 py-1.5 rounded-lg border border-[#D8E2F0] text-xs"
                  />
                  <button
                    type="button"
                    onClick={addSkill}
                    className="px-3 py-1.5 bg-[#EAF0FF] text-[#6655F5] font-bold text-xs rounded-lg hover:bg-[#d8d4fd] transition"
                  >
                    +
                  </button>
                </div>

                {/* Préférences */}
                <div className="pt-3 border-t border-[#D8E2F0]/80">
                  <label className="block text-xs font-bold text-[#142746] mb-1">
                    Préférences
                  </label>
                  <input
                    type="text"
                    value={formData.preferences?.contract ? `${formData.preferences.contract} · ${formData.preferences.location}, ${formData.preferences.mode}` : ''}
                    onChange={(e) => setFormData({ 
                      ...formData, 
                      preferences: { ...formData.preferences, contract: e.target.value } 
                    })}
                    placeholder="CDI ou stage · Casablanca, Rabat, hybride"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] text-xs text-[#142746]"
                  />
                </div>
              </div>

            </div>

          </div>

          {/* Bottom Actions matching screenshot */}
          <div className="flex items-center justify-end gap-4 pt-6 border-t border-[#D8E2F0]">
            <button
              type="button"
              onClick={() => {
                setFormData(userData);
              }}
              className="px-6 py-3 rounded-xl border border-[#D8E2F0] hover:bg-gray-50 text-xs font-bold text-[#142746] transition"
            >
              Annuler
            </button>

            <button
              type="submit"
              className="px-6 py-3 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-md"
            >
              Enregistrer les modifications
            </button>
          </div>

        </form>

      </div>

    </div>
  );
}
