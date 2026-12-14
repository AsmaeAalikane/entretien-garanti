import React from 'react';
import { useApp } from './context/AppContext';
import Sidebar from './components/Sidebar';

// 9 UI/UX Screens
import HomePage from './pages/HomePage';
import SignUpPage from './pages/SignUpPage';
import SignInPage from './pages/SignInPage';
import DashboardPage from './pages/DashboardPage';
import UploadCvPage from './pages/UploadCvPage';
import OffersPage from './pages/OffersPage';
import HistoryPage from './pages/HistoryPage';
import DocumentsPage from './pages/DocumentsPage';
import ProfilePage from './pages/ProfilePage';
import SuiviCandidaturesPage from './pages/SuiviCandidaturesPage';

import { CheckCircle2, AlertTriangle, Info, X } from 'lucide-react';

export default function App() {
  const { currentPage, isAuthenticated, notification } = useApp();

  // Public Screens
  if (currentPage === 'home') {
    return (
      <div className="relative min-h-screen bg-[#F6F8FC]">
        <HomePage />
        {notification && <NotificationToast notification={notification} />}
      </div>
    );
  }

  if (currentPage === 'signup') {
    return (
      <div className="relative min-h-screen bg-[#F6F8FC]">
        <SignUpPage />
        {notification && <NotificationToast notification={notification} />}
      </div>
    );
  }

  if (currentPage === 'login') {
    return (
      <div className="relative min-h-screen bg-[#F6F8FC]">
        <SignInPage />
        {notification && <NotificationToast notification={notification} />}
      </div>
    );
  }

  // All authenticated pages show the Sidebar
  const isSidebarPage = ['dashboard', 'profile', 'upload_cv', 'offers', 'history', 'documents', 'suivi'].includes(currentPage);

  return (
    <div className="flex min-h-screen bg-[#F6F8FC]">
      
      {/* Dark Navy Sidebar */}
      {isSidebarPage && <Sidebar />}

      {/* Main Screen Content */}
      <main className="flex-1 min-w-0 flex flex-col">
        {currentPage === 'dashboard' && <DashboardPage />}
        {currentPage === 'profile' && <ProfilePage />}
        {currentPage === 'upload_cv' && <UploadCvPage />}
        {currentPage === 'offers' && <OffersPage />}
        {currentPage === 'history' && <HistoryPage />}
        {currentPage === 'documents' && <DocumentsPage />}
        {currentPage === 'suivi' && <SuiviCandidaturesPage />}
      </main>

      {/* Floating Toast Notification */}
      {notification && <NotificationToast notification={notification} />}

    </div>
  );
}

function NotificationToast({ notification }) {
  const isSuccess = notification.type === 'success';
  const isWarning = notification.type === 'warning';

  return (
    <div className="fixed bottom-6 right-6 z-50 max-w-md animate-fade-in">
      <div className={`p-4 rounded-xl shadow-xl border flex items-center gap-3 ${
        isSuccess 
          ? 'bg-emerald-50 border-emerald-200 text-emerald-900' 
          : isWarning
          ? 'bg-amber-50 border-amber-200 text-amber-900'
          : 'bg-[#142F59] border-[#19365F] text-white'
      }`}>
        {isSuccess ? (
          <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
        ) : isWarning ? (
          <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
        ) : (
          <Info className="w-5 h-5 text-purple-300 shrink-0" />
        )}
        <p className="text-xs font-semibold leading-relaxed">{notification.message}</p>
      </div>
    </div>
  );
}
