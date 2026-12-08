import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import '@fontsource-variable/jetbrains-mono'
import '@fontsource-variable/plus-jakarta-sans'
import './index.css'
import App from './App.tsx'
import { AuthProvider } from './auth/AuthProvider.tsx'
import { fetchDevKey, reloadOnSigninLink } from './auth/devKey.ts'
import { I18nProvider } from './i18n/I18nProvider.tsx'
import { PostingProvider } from './posting/PostingProvider.tsx'
import { TeamProvider } from './team/TeamProvider.tsx'
import { ThemeProvider } from './theme/ThemeProvider.tsx'

// Asked once, outside React: StrictMode runs an effect twice, and the code
// of the sign-in link is gone from the address after the first read.
const signedIn = import.meta.env.DEV ? fetchDevKey() : null
const devKey = signedIn ? () => signedIn : undefined
if (import.meta.env.DEV) reloadOnSigninLink()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <I18nProvider>
        <PostingProvider>
          <AuthProvider devKey={devKey}>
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
