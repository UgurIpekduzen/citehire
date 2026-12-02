import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import '@fontsource-variable/jetbrains-mono'
import '@fontsource-variable/plus-jakarta-sans'
import './index.css'
import App from './App.tsx'
import { AuthProvider } from './auth/AuthProvider.tsx'
import { fetchDevKey } from './auth/devKey.ts'
import { I18nProvider } from './i18n/I18nProvider.tsx'
import { PostingProvider } from './posting/PostingProvider.tsx'
import { TeamProvider } from './team/TeamProvider.tsx'
import { ThemeProvider } from './theme/ThemeProvider.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <I18nProvider>
        <PostingProvider>
          <AuthProvider devKey={import.meta.env.DEV ? fetchDevKey : undefined}>
            <TeamProvider>
              <BrowserRouter>
                <App />
              </BrowserRouter>
            </TeamProvider>
          </AuthProvider>
        </PostingProvider>
      </I18nProvider>
    </ThemeProvider>
  </StrictMode>,
)
