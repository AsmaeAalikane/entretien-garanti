/**
 * Service API pour la communication Frontend React <-> Backend Python (FastAPI / Flask)
 * 
 * Actuellement configuré pour fonctionner en mode Frontend Démonstration (mock/state local),
 * et prêt pour l'intégration finale avec les camarades de l'équipe (DB, Scraping, IA).
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

export const apiService = {
  
  // ==========================================
  // 1. AUTHENTIFICATION (Pour l'étudiant BD)
  // ==========================================
  async login(email, password) {
    // Appel réel quand le backend sera prêt :
    // const res = await fetch(`${API_BASE_URL}/auth/login`, {
    //   method: 'POST',
    //   headers: { 'Content-Type': 'application/json' },
    //   body: JSON.stringify({ email, password })
    // });
    // return res.json();
    return { success: true, token: "mock_jwt_token", user: { email, name: "Salma El Mansouri" } };
  },

  async register(userData) {
    // const res = await fetch(`${API_BASE_URL}/auth/register`, {
    //   method: 'POST',
    //   headers: { 'Content-Type': 'application/json' },
    //   body: JSON.stringify(userData)
    // });
    // return res.json();
    return { success: true, message: "Compte créé avec succès" };
  },

  // ==========================================
  // 2. EXTRACTION CV PAR LLM (Pour l'étudiant IA)
  // ==========================================
  async extractCv(file) {
    // const formData = new FormData();
    // formData.append('file', file);
    // const res = await fetch(`${API_BASE_URL}/ai/extract-cv`, {
    //   method: 'POST',
    //   body: formData
    // });
    // return res.json();
    return {
      personal: "Salma El Mansouri · Casablanca, Maroc",
      experiences: "Data Analyst Junior · Atlas Data Lab · 2024—2026",
      education: "Master Data Science · Université Hassan II · 2024",
      skills: ["Python", "SQL", "Power BI"],
      languages: "Français, anglais, arabe · Google Data Analytics"
    };
  },

  // ==========================================
  // 3. OFFRES D'EMPLOI SCRAPPÉES (Pour l'étudiant Scraping)
  // ==========================================
  async getRecommendedOffers(filters = {}) {
    // const params = new URLSearchParams(filters).toString();
    // const res = await fetch(`${API_BASE_URL}/offers/recommendations?${params}`);
    // return res.json();
    return [];
  },

  // ==========================================
  // 4. GÉNÉRATION DE DOCUMENTS PAR IA (Pour l'étudiant IA)
  // ==========================================
  async generateCoverLetter(candidateProfile, jobOffer) {
    // const res = await fetch(`${API_BASE_URL}/ai/generate-cover-letter`, {
    //   method: 'POST',
    //   headers: { 'Content-Type': 'application/json' },
    //   body: JSON.stringify({ candidateProfile, jobOffer })
    // });
    // return res.json();
    return {
      content: `À l'attention du Responsable Recrutement de ${jobOffer.company},\n\nJe souhaite vous soumettre ma candidature pour le poste de ${jobOffer.title}...\n\nCordialement,\n${candidateProfile.name}`
    };
  },

  // ==========================================
  // 5. CANDIDATURES ET HISTORIQUE (Pour l'étudiant BD)
  // ==========================================
  async getApplicationsHistory() {
    // const res = await fetch(`${API_BASE_URL}/applications`);
    // return res.json();
    return [];
  },

  async updateApplicationStatus(applicationId, newStatus) {
    // const res = await fetch(`${API_BASE_URL}/applications/${applicationId}`, {
    //   method: 'PATCH',
    //   headers: { 'Content-Type': 'application/json' },
    //   body: JSON.stringify({ status: newStatus })
    // });
    // return res.json();
    return { success: true };
  }
};
