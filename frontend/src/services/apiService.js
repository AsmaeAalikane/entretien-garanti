/**
 * Service API — Entretien Garanti
 * 
 * Centralise la communication HTTP entre le frontend React et l'API FastAPI.
 * Gère l'authentification réelle (JWT, OAuth2, register, me)
 * et définit les contrats d'intégration pour les futures fonctionnalités.
 */

const RAW_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1';
export const API_BASE_URL = RAW_URL.replace(/\/+$/, '');

/**
 * Calcule la taille d'une chaîne en octets UTF-8.
 * Requis pour valider la limite de 72 octets de bcrypt côté frontend.
 */
export function getUtf8ByteLength(str) {
  if (!str) return 0;
  if (typeof TextEncoder !== 'undefined') {
    return new TextEncoder().encode(str).length;
  }
  return unescape(encodeURIComponent(str)).length;
}

/**
 * Extrait et formate les messages d'erreur renvoyés par FastAPI.
 * Gère à la fois les chaînes `detail` directes et les tableaux d'erreurs Pydantic (422).
 */
export function formatFastApiError(errorData, fallbackMessage = "Une erreur est survenue") {
  if (!errorData) return fallbackMessage;

  if (typeof errorData.detail === 'string') {
    return errorData.detail;
  }

  if (Array.isArray(errorData.detail)) {
    const messages = errorData.detail.map(err => {
      const field = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : '';
      return field ? `${field}: ${err.msg}` : err.msg;
    });
    return messages.join(' — ');
  }

  if (errorData.message) return errorData.message;
  return fallbackMessage;
}

/**
 * Erreur personnalisée pour transporter le statut HTTP, le code sémantique et les détails FastAPI.
 */
export class ApiError extends Error {
  constructor(message, status = 500, code = 'UNKNOWN_ERROR', data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

/**
 * Traduit une erreur API en message utilisateur selon la langue (FR / EN).
 */
export function getLocalizedApiErrorMessage(err, language = 'fr') {
  const isEn = language === 'en';

  if (!err) {
    return isEn ? "An unexpected error occurred." : "Une erreur inattendue est survenue.";
  }

  // Erreur réseau ou backend inaccessible (status 0 ou codes proxy 502, 503, 504)
  if (err.status === 0 || err.code === 'NETWORK_ERROR' || err.code === 'SERVER_UNAVAILABLE' || [502, 503, 504].includes(err.status)) {
    return isEn 
      ? "Unable to connect to the server. Please try again."
      : "Impossible de contacter le serveur. Veuillez réessayer.";
  }

  // Conflit email déjà utilisé (409)
  if (err.status === 409 || err.code === 'EMAIL_ALREADY_EXISTS') {
    return isEn 
      ? "This email address is already registered."
      : "Cette adresse email est déjà utilisée.";
  }

  // Identifiants incorrects (401)
  if (err.status === 401 || err.code === 'UNAUTHORIZED') {
    return isEn 
      ? "Incorrect email or password."
      : "Email ou mot de passe incorrect.";
  }

  // Erreur de validation Pydantic (422)
  if (err.status === 422 || err.code === 'VALIDATION_ERROR') {
    if (err.message && err.message !== "Données de formulaire invalides.") {
      return err.message;
    }
    return isEn ? "Invalid form data." : "Données de formulaire invalides.";
  }

  // Endpoint introuvable (404)
  if (err.status === 404 || err.code === 'NOT_FOUND') {
    return isEn 
      ? "Authentication service is unavailable."
      : "Le service d'authentification est indisponible.";
  }

  // Erreur interne serveur (500)
  if (err.status >= 500) {
    return isEn 
      ? "An internal server error occurred."
      : "Une erreur interne du serveur est survenue.";
  }

  return err.message || (isEn ? "An unexpected error occurred." : "Une erreur inattendue est survenue.");
}

/**
 * Lit le corps d'une réponse de façon sécurisée (JSON ou texte).
 */
async function parseResponseBody(res) {
  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      return await res.json();
    } catch (_) {
      return null;
    }
  }
  try {
    const text = await res.text();
    return text ? { detail: text } : null;
  } catch (_) {
    return null;
  }
}

/**
 * Génère les initiales (1 à 2 lettres) à partir du nom d'une entreprise.
 */
function buildCompanyInitials(companyName) {
  if (!companyName || typeof companyName !== 'string') return 'EG';
  const words = companyName.trim().split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  return words[0].slice(0, 2).toUpperCase();
}

/**
 * Convertit un élément OffreRecommandee renvoyé par GET /api/v1/matching/recommandations
 * vers le format attendu par l'interface OffersPage.jsx.
 */
export function mapRecommendationToOffer(item) {
  const score = Math.round(Number(item?.score_matching ?? 0));
  const details = item?.details || {};
  const communes = Array.isArray(details.competences_communes) ? details.competences_communes : [];
  const manquantes = Array.isArray(details.competences_manquantes) ? details.competences_manquantes : [];
  const souhaitees = Array.isArray(details.competences_souhaitees_communes)
    ? details.competences_souhaitees_communes
    : [];

  const totalRequired = communes.length + manquantes.length;
  const skillsProgress = totalRequired > 0
    ? Math.round((communes.length / totalRequired) * 100)
    : score;

  const matchCategory = score >= 85
    ? 'Excellent match'
    : score >= 70
    ? 'Bon match'
    : 'Match modéré';

  const badgeStyle = score >= 85
    ? 'purple'
    : score >= 70
    ? 'navy'
    : 'lightblue';

  const positiveReason = communes.length > 0
    ? `Compétences correspondantes détectées : ${communes.join(', ')}.`
    : (item?.explication_score || 'Compatibilité calculée par proximité sémantique avec votre CV.');

  const improvementArea = manquantes.length > 0
    ? `Compétences demandées à renforcer : ${manquantes.join(', ')}.`
    : 'Aucune compétence exigée manquante identifiée.';

  return {
    id: item.id_offre,
    idMatching: item.id_matching,
    title: item.titre,
    company: item.entreprise,
    companyInitials: buildCompanyInitials(item.entreprise),
    city: item.ville || 'Non spécifiée',
    contract: item.type_contrat || 'Non spécifié',
    modeTravail: item.mode_travail || 'non_specifie',
    dateLimite: item.date_limite || null,
    url: item.url || null,
    matchScore: score,
    matchCategory,
    badgeStyle,
    dejaCandidat: Boolean(item.deja_candidat),
    description: item.explication_score || 'Offre recommandée selon votre profil CV.',
    skills: Array.from(new Set([...communes, ...souhaitees, ...manquantes])),
    matchedSkills: communes,
    missingSkills: manquantes,
    bonusSkills: souhaitees,
    cosinus: details.cosinus ?? null,
    villeCorrespond: details.ville_correspond ?? null,
    whyMatch: {
      matchingSkillsCount: totalRequired > 0 ? `${communes.length} sur ${totalRequired}` : `${score}%`,
      progress: skillsProgress,
      positiveReason,
      improvementArea
    }
  };
}

/**
 * Exécute une requête authentifiée JSON vers l'API FastAPI et gère les erreurs courantes.
 */
async function requestWithAuth(path, token, { method = 'GET', body = null, defaultError = "Erreur lors de l'appel API." } = {}) {
  if (!token) {
    throw new ApiError("Jeton d'authentification manquant.", 401, 'UNAUTHORIZED');
  }

  let res;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/json',
        ...(body && !(body instanceof FormData) ? { 'Content-Type': 'application/json' } : {})
      },
      ...(body ? { body: body instanceof FormData ? body : JSON.stringify(body) } : {})
    });
  } catch (networkError) {
    throw new ApiError(
      "Impossible de contacter le serveur. Veuillez réessayer.",
      0,
      'NETWORK_ERROR',
      networkError
    );
  }

  if (!res.ok) {
    const errorData = await parseResponseBody(res);
    let code = 'UNKNOWN_ERROR';
    if (res.status === 401) code = 'UNAUTHORIZED';
    else if (res.status === 403) code = 'FORBIDDEN';
    else if (res.status === 404) code = 'NOT_FOUND';
    else if (res.status === 422) code = 'VALIDATION_ERROR';
    else if ([502, 503, 504].includes(res.status)) code = 'SERVER_UNAVAILABLE';
    else if (res.status >= 500) code = 'SERVER_ERROR';

    const formattedMessage = formatFastApiError(errorData, defaultError);
    throw new ApiError(formattedMessage, res.status, code, errorData);
  }

  return await res.json();
}

export const apiService = {
  // ==========================================================================
  // 1. AUTHENTIFICATION RÉELLE (FastAPI / PostgreSQL)
  // ==========================================================================

  /**
   * Inscription d'un nouvel utilisateur.
   * Endpoint: POST /api/v1/auth/register
   * Body JSON: { email, password, full_name }
   * 
   * @param {Object} payload { email, password, fullName }
   * @returns {Promise<{ id: string, email: string, full_name: string|null, created_at: string|null }>}
   */
  async register({ email, password, fullName }) {
    const body = {
      email: email.trim(),
      password: password,
      full_name: fullName?.trim() || null
    };

    let res;
    try {
      res = await fetch(`${API_BASE_URL}/auth/register`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json'
        },
        body: JSON.stringify(body)
      });
    } catch (networkError) {
      throw new ApiError(
        "Impossible de contacter le serveur. Veuillez réessayer.",
        0,
        'NETWORK_ERROR',
        networkError
      );
    }

    if (!res.ok) {
      const errorData = await parseResponseBody(res);
      let code = 'UNKNOWN_ERROR';
      let defaultMsg = "Erreur lors de la création du compte.";

      if (res.status === 409) {
        code = 'EMAIL_ALREADY_EXISTS';
        defaultMsg = "Cette adresse email est déjà utilisée.";
      } else if (res.status === 422) {
        code = 'VALIDATION_ERROR';
        defaultMsg = "Données de formulaire invalides.";
      } else if (res.status === 404) {
        code = 'NOT_FOUND';
        defaultMsg = "Le service d'inscription est introuvable.";
      } else if ([502, 503, 504].includes(res.status)) {
        code = 'SERVER_UNAVAILABLE';
        defaultMsg = "Impossible de contacter le serveur. Veuillez réessayer.";
      } else if (res.status >= 500) {
        code = 'SERVER_ERROR';
        defaultMsg = "Une erreur interne du serveur est survenue.";
      }

      const formattedMessage = formatFastApiError(errorData, defaultMsg);
      throw new ApiError(formattedMessage, res.status, code, errorData);
    }

    return await res.json();
  },

  /**
   * Connexion OAuth2 Password.
   * Endpoint: POST /api/v1/auth/login
   * Body form-urlencoded: username (email) & password
   * 
   * @param {Object} credentials { email, password }
   * @returns {Promise<{ access_token: string, token_type: string }>}
   */
  async login({ email, password }) {
    const formData = new URLSearchParams();
    formData.append('username', email.trim());
    formData.append('password', password);

    let res;
    try {
      res = await fetch(`${API_BASE_URL}/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
          'Accept': 'application/json'
        },
        body: formData.toString()
      });
    } catch (networkError) {
      throw new ApiError(
        "Impossible de contacter le serveur. Veuillez réessayer.",
        0,
        'NETWORK_ERROR',
        networkError
      );
    }

    if (!res.ok) {
      const errorData = await parseResponseBody(res);
      let code = 'UNKNOWN_ERROR';
      let defaultMsg = "Erreur lors de la connexion.";

      if (res.status === 401) {
        code = 'UNAUTHORIZED';
        defaultMsg = "Email ou mot de passe incorrect.";
      } else if (res.status === 422) {
        code = 'VALIDATION_ERROR';
        defaultMsg = "Format des identifiants invalide.";
      } else if (res.status === 404) {
        code = 'NOT_FOUND';
        defaultMsg = "Le service de connexion est introuvable.";
      } else if ([502, 503, 504].includes(res.status)) {
        code = 'SERVER_UNAVAILABLE';
        defaultMsg = "Impossible de contacter le serveur. Veuillez réessayer.";
      } else if (res.status >= 500) {
        code = 'SERVER_ERROR';
        defaultMsg = "Une erreur interne du serveur est survenue.";
      }

      const formattedMessage = formatFastApiError(errorData, defaultMsg);
      throw new ApiError(formattedMessage, res.status, code, errorData);
    }

    return await res.json();
  },

  /**
   * Récupération de l'utilisateur authentifié courant.
   * Endpoint: GET /api/v1/auth/me
   * Header: Authorization: Bearer <access_token>
   * 
   * @param {string} token Jeton d'accès JWT
   * @returns {Promise<{ id: string, email: string, full_name: string|null, created_at: string|null }>}
   */
  async getCurrentUser(token) {
    if (!token) {
      throw new ApiError("Jeton d'authentification manquant.", 401, 'UNAUTHORIZED');
    }

    let res;
    try {
      res = await fetch(`${API_BASE_URL}/auth/me`, {
        method: 'GET',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Accept': 'application/json'
        }
      });
    } catch (networkError) {
      throw new ApiError(
        "Impossible de contacter le serveur pour vérifier la session.",
        0,
        'NETWORK_ERROR',
        networkError
      );
    }

    if (!res.ok) {
      const errorData = await parseResponseBody(res);
      let code = 'UNKNOWN_ERROR';
      let defaultMsg = "Session invalide ou expirée.";

      if (res.status === 401) {
        code = 'UNAUTHORIZED';
        defaultMsg = "Session expirée. Veuillez vous reconnecter.";
      } else if ([502, 503, 504].includes(res.status)) {
        code = 'SERVER_UNAVAILABLE';
        defaultMsg = "Serveur indisponible pour vérifier la session.";
      } else if (res.status >= 500) {
        code = 'SERVER_ERROR';
        defaultMsg = "Une erreur interne du serveur est survenue.";
      }

      const formattedMessage = formatFastApiError(errorData, defaultMsg);
      throw new ApiError(formattedMessage, res.status, code, errorData);
    }

    return await res.json();
  },

  // ==========================================================================
  // 2. MATCHING & OFFRES RECOMMANDÉES (FastAPI / PostgreSQL - Section 3)
  // ==========================================================================

  /**
   * Lance le calcul du matching IA pour l'utilisateur connecté.
   * Endpoint: POST /api/v1/matching/lancer
   *
   * @param {string} token Jeton d'accès JWT
   * @returns {Promise<Array>} Liste des ResultatMatching calculés
   */
  async launchMatching(token) {
    return await requestWithAuth('/matching/lancer', token, {
      method: 'POST',
      defaultError: "Impossible de lancer le matching pour ce profil."
    });
  },

  /**
   * Récupère les offres recommandées persistées pour le profil connecté.
   * Endpoint: GET /api/v1/matching/recommandations
   *
   * @param {string} token Jeton d'accès JWT
   * @param {Object} options { limit, offset }
   * @returns {Promise<{ total: number, limit: number, offset: number, items: Array, message: string|null }>}
   */
  async getRecommendedOffers(token, { limit = 50, offset = 0 } = {}) {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset)
    });
    const data = await requestWithAuth(`/matching/recommandations?${params.toString()}`, token, {
      method: 'GET',
      defaultError: "Impossible de charger les offres recommandées."
    });
    const rawItems = Array.isArray(data?.items) ? data.items : [];
    return {
      total: Number(data?.total ?? rawItems.length),
      limit: Number(data?.limit ?? limit),
      offset: Number(data?.offset ?? offset),
      items: rawItems.map(mapRecommendationToOffer),
      message: data?.message || null
    };
  },

  // ==========================================================================
  // 3. CV, LETTRES ET CANDIDATURES
  // ==========================================================================

  /**
   * Envoie un CV (PDF ou DOCX) et renvoie le profil analysé et enregistré.
   * Endpoint: POST /api/v1/cv/upload (multipart, champ "fichier")
   */
  async extractCv(file, token) {
    const formData = new FormData();
    formData.append('fichier', file);
    return await requestWithAuth('/cv/upload', token, {
      method: 'POST',
      body: formData,
      defaultError: "Impossible d'analyser ce CV."
    });
  },

  /**
   * Rédige la lettre de motivation d'une offre (compte une lettre du quota).
   * Endpoint: POST /api/v1/documents/generate
   */
  async generateCoverLetter(token, idOffre, langue = 'fr') {
    return await requestWithAuth('/documents/generate', token, {
      method: 'POST',
      body: { id_offre: idOffre, langue },
      defaultError: "Impossible de générer la lettre de motivation."
    });
  },

  /**
   * Enregistre une candidature avec sa lettre.
   * Endpoint: POST /api/v1/candidatures
   */
  async createApplication(token, { idMatching = null, idOffre = null, lettre = null }) {
    return await requestWithAuth('/candidatures', token, {
      method: 'POST',
      body: { id_matching: idMatching, id_offre: idMatching ? null : idOffre, lettre_motivation: lettre },
      defaultError: "Impossible d'enregistrer la candidature."
    });
  },

  async exportDocument({ contenu, titre, format }, token) {
    if (!token) {
      throw new ApiError("Jeton d'authentification manquant.", 401, 'UNAUTHORIZED');
    }

    let res;
    try {
      res = await fetch(`${API_BASE_URL}/documents/export`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
          'Accept': format === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        },
        body: JSON.stringify({ contenu, titre, format })
      });
    } catch (networkError) {
      throw new ApiError(
        "Impossible de contacter le serveur. Veuillez réessayer.",
        0,
        'NETWORK_ERROR',
        networkError
      );
    }

    if (!res.ok) {
      const errorData = await parseResponseBody(res);
      throw new ApiError(
        formatFastApiError(errorData, "L'export du document a échoué."),
        res.status,
        res.status === 401 ? 'UNAUTHORIZED' : 'EXPORT_ERROR',
        errorData
      );
    }

    const disposition = res.headers.get('content-disposition') || '';
    const match = disposition.match(/filename="([^"]+)"/i);
    return {
      blob: await res.blob(),
      filename: match ? match[1] : `candidature.${format}`
    };
  },

  /**
   * Liste les candidatures de l'utilisateur connecté.
   * Endpoint: GET /api/v1/candidatures
   */
  async getApplicationsHistory(token, { limit = 100, offset = 0 } = {}) {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    const data = await requestWithAuth(`/candidatures?${params.toString()}`, token, {
      defaultError: "Impossible de charger les candidatures."
    });
    return Array.isArray(data?.items) ? data.items : [];
  }
};
