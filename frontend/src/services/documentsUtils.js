export const LIMITE_CONTENU_EXPORT = 50000;
export const LIMITE_TITRE_EXPORT = 120;

export function comparerLignesTexte(versionGeneree, versionActuelle) {
  const anciennes = String(versionGeneree || '').split('\n');
  const nouvelles = String(versionActuelle || '').split('\n');
  const lignes = Array.from({ length: anciennes.length + 1 }, () =>
    Array(nouvelles.length + 1).fill(0)
  );

  for (let i = anciennes.length - 1; i >= 0; i -= 1) {
    for (let j = nouvelles.length - 1; j >= 0; j -= 1) {
      lignes[i][j] = anciennes[i] === nouvelles[j]
        ? lignes[i + 1][j + 1] + 1
        : Math.max(lignes[i + 1][j], lignes[i][j + 1]);
    }
  }

  const resultat = [];
  let i = 0;
  let j = 0;
  while (i < anciennes.length && j < nouvelles.length) {
    if (anciennes[i] === nouvelles[j]) {
      resultat.push({ type: 'inchange', texte: nouvelles[j], ligneAvant: i + 1, ligneApres: j + 1 });
      i += 1;
      j += 1;
    } else if (lignes[i + 1][j] >= lignes[i][j + 1]) {
      resultat.push({ type: 'supprime', texte: anciennes[i], ligneAvant: i + 1, ligneApres: null });
      i += 1;
    } else {
      resultat.push({ type: 'ajoute', texte: nouvelles[j], ligneAvant: null, ligneApres: j + 1 });
      j += 1;
    }
  }

  while (i < anciennes.length) {
    resultat.push({ type: 'supprime', texte: anciennes[i], ligneAvant: i + 1, ligneApres: null });
    i += 1;
  }
  while (j < nouvelles.length) {
    resultat.push({ type: 'ajoute', texte: nouvelles[j], ligneAvant: null, ligneApres: j + 1 });
    j += 1;
  }
  return resultat;
}

const COMPETENCES_TECHNIQUES_CONNUES = [
  'Python', 'SQL', 'PostgreSQL', 'MySQL', 'MongoDB', 'Redis', 'Elasticsearch',
  'JavaScript', 'TypeScript', 'React', 'Angular', 'Vue', 'Node.js', 'Express',
  'HTML', 'CSS', 'Tailwind', 'Java', 'C++', 'C#', '.NET', 'PHP', 'Laravel',
  'Symfony', 'Spring', 'Django', 'Flask', 'FastAPI', 'Docker', 'Kubernetes',
  'AWS', 'Azure', 'GCP', 'Google Cloud', 'Git', 'GitHub', 'GitLab', 'Linux',
  'Bash', 'Terraform', 'Jenkins', 'CI/CD', 'REST', 'GraphQL', 'Kafka',
  'RabbitMQ', 'TensorFlow', 'PyTorch', 'Pandas', 'NumPy', 'Scikit-learn',
  'Machine Learning', 'Deep Learning', 'Data Science', 'Power BI', 'Tableau',
  'Excel', 'DAX', 'SAP', 'Salesforce', 'Agile', 'Scrum',
];

export function detecterCompetencesAbsentes(texte, competencesProfil) {
  if (!Array.isArray(competencesProfil) || competencesProfil.length === 0) {
    return { disponibles: false, absentes: [] };
  }

  const profilNormalise = new Set(
    competencesProfil
      .filter((competence) => typeof competence === 'string')
      .map((competence) => competence.trim().toLowerCase())
  );
  const texteNormalise = ` ${String(texte || '').toLowerCase()} `;

  const absentes = COMPETENCES_TECHNIQUES_CONNUES.filter((competence) => {
    const normalisee = competence.toLowerCase();
    if (profilNormalise.has(normalisee)) return false;

    const position = texteNormalise.indexOf(normalisee);
    if (position < 0) return false;
    const avant = texteNormalise[position - 1];
    const apres = texteNormalise[position + normalisee.length];
    return (!avant || !/[a-z0-9]/i.test(avant)) && (!apres || !/[a-z0-9]/i.test(apres));
  });

  return { disponibles: true, absentes: [...new Set(absentes)] };
}

export function calculerStatutDocument({
  texteEditeur,
  texteSauvegarde,
  texteGenere,
  valide = false,
}) {
  if (valide && texteEditeur === texteSauvegarde) return 'Validé';
  if (
    texteEditeur !== texteSauvegarde ||
    (typeof texteSauvegarde === 'string' &&
      typeof texteGenere === 'string' &&
      texteSauvegarde !== texteGenere)
  ) {
    return 'Modifié';
  }
  return 'Brouillon';
}

function tronquerProprement(valeur, limite) {
  const texte = String(valeur || '').trim();
  if (texte.length <= limite) return texte;
  const tronque = texte.slice(0, limite).trimEnd();
  return tronque || texte.slice(0, limite);
}

export function preparerExportDocument({ contenu, titre, format }) {
  const contenuPropre = String(contenu || '').trim();
  const titrePropre = tronquerProprement(titre || 'candidature', LIMITE_TITRE_EXPORT);
  return {
    contenu: contenuPropre,
    titre: titrePropre,
    format: format === 'docx' ? 'docx' : format === 'pdf' ? 'pdf' : null,
  };
}

export function nombreDeMots(texte) {
  const mots = String(texte || '').trim().match(/\S+/g);
  return mots ? mots.length : 0;
}
