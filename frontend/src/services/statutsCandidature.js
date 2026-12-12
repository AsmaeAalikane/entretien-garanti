export const STATUTS_CANDIDATURE = [
  { valeur: 'POSTULEE', libelle: 'Envoyée', badge: 'bg-[#0E1E38] text-white' },
  { valeur: 'ACCEPTE', libelle: 'Réponse', badge: 'bg-[#EAF0FF] text-[#142F59]' },
  { valeur: 'ENTRETIEN', libelle: 'Entretien', badge: 'bg-[#6655F5] text-white' },
  { valeur: 'REFUS', libelle: 'Refus', badge: 'bg-red-100 text-red-700' },
];

const PAR_VALEUR = Object.fromEntries(STATUTS_CANDIDATURE.map((statut) => [statut.valeur, statut]));

export function statutDepuisValeur(valeur) {
  return PAR_VALEUR[valeur] || { valeur, libelle: valeur || 'Inconnu', badge: 'bg-[#F6F8FC] text-[#142746]' };
}

export function resumeComplet(resume = {}) {
  return Object.fromEntries(
    STATUTS_CANDIDATURE.map(({ valeur }) => [valeur, Number(resume[valeur]) || 0])
  );
}

export function etapesEntonnoir(resume = {}) {
  const comptes = resumeComplet(resume);
  const envoyees = comptes.POSTULEE + comptes.ACCEPTE + comptes.ENTRETIEN + comptes.REFUS;
  const reponses = comptes.ACCEPTE + comptes.ENTRETIEN + comptes.REFUS;
  const pourcentage = (nombre) => (envoyees === 0 ? 0 : Math.round((nombre / envoyees) * 100));
  return [
    { cle: 'envoyees', libelle: 'Envoyées', nombre: envoyees, pourcentage: envoyees === 0 ? 0 : 100 },
    { cle: 'reponses', libelle: 'Réponses reçues', nombre: reponses, pourcentage: pourcentage(reponses) },
    { cle: 'entretiens', libelle: 'Entretiens', nombre: comptes.ENTRETIEN, pourcentage: pourcentage(comptes.ENTRETIEN) },
  ];
}

export function regleArretActive(resume = {}) {
  return resumeComplet(resume).ENTRETIEN > 0;
}
