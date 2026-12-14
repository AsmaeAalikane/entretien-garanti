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
  // 2. FONCTIONNALITÉS MÉTIER EN ATTENTE D'INTÉGRATION BACKEND
  // (Ces méthodes utilisent pour l'instant un comportement local ou prévisionnel
  // en attendant que les endpoints correspondants soient développés par l'équipe)
  // ==========================================================================

  async extractCv(file) {
    // En attente de l'endpoint POST /api/v1/cv/upload
    return null;
  },

  async getRecommendedOffers(filters = {}) {
    // En attente de l'endpoint GET /api/v1/offers/recommendations
    return [];
  },

  async generateCoverLetter(candidateProfile, jobOffer) {
    // En attente de l'endpoint POST /api/v1/documents/generate
    return null;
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

  async getApplicationsHistory() {
    // En attente de l'endpoint GET /api/v1/applications
    return [];
  }
};
