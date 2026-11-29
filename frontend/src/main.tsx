import { App as AntApp, ConfigProvider } from 'antd'
import ruRU from 'antd/locale/ru_RU'
import dayjs from 'dayjs'
import 'dayjs/locale/ru'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './styles.css'

dayjs.locale('ru')

// тема в духе v0: нейтральная палитра, чёрный акцент, тонкие рамки, без теней
const theme = {
  token: {
    colorPrimary: '#171717',
    colorInfo: '#171717',
    colorText: '#171717',
    colorTextSecondary: '#737373',
    colorBorder: '#e5e5e5',
    colorBorderSecondary: '#e5e5e5',
    colorBgLayout: '#fafafa',
    borderRadius: 10,
    fontSize: 15,
    fontFamily: "'Geist', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
    boxShadow: 'none',
    boxShadowSecondary: '0 8px 24px rgba(0,0,0,.08)',
  },
  components: {
    Button: { primaryShadow: 'none', defaultShadow: 'none', fontWeight: 500 },
    Select: { optionSelectedBg: '#f5f5f5' },
    Tag: { defaultBg: '#f5f5f5' },
  },
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider locale={ruRU} theme={theme}>
      <AntApp>
        <App />
      </AntApp>
    </ConfigProvider>
  </StrictMode>,
)
