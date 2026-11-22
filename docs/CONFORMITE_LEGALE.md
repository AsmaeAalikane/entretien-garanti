# Matrice de Conformité Légale (Loi 09-08 Maroc / RGPD)[cite: 2]

| Exigence Légale (Loi 09-08 Maroc / RGPD) | Application concrète dans « Entretien Garanti » | Mesure Technique Implémentée |
| :--- | :--- | :--- |
| **Consentement préalable** (Art. 4 Loi 09-08) | L'utilisateur accepte explicitement le traitement de son CV avant l'analyse par l'IA. | Case à cocher obligatoire lors de l'inscription et de l'upload du CV. |
| **Finalité limitée** (Art. 3 Loi 09-08) | Les données extraites du CV servent uniquement à générer des candidatures pour l'utilisateur. | Aucune revente ou partage de données avec des recruteurs tiers sans action de l'utilisateur. |
| **Minimisation & Transfert IA** | Éviter d'envoyer des données sensibles inutiles aux API externes (OpenAI). | Anonymisation optionnelle (masquage du numéro de téléphone/adresse) avant l'envoi du prompt. |
| **Sécurité & Confidentialité** (Art. 23) | Protection des comptes utilisateurs et des clés d'accès aux services tiers. | Hashage des mots de passe (bcrypt), authentification JWT, et isolation des clés dans `.env`[cite: 2]. |
| **Droit d'accès et de suppression** (Art. 7 & 8) | Le candidat peut consulter, modifier ou supprimer définitivement son compte et ses CV. | Bouton « Supprimer mon compte » exécutant un effacement en cascade (`ON DELETE CASCADE`) en base de données. |