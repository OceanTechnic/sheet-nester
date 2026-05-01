import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import {createTheme, MantineProvider} from '@mantine/core';
import './index.css';
import App from './App.tsx';
import '@mantine/core/styles.css';

const theme = createTheme({
    primaryColor: 'red'
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MantineProvider theme={theme} defaultColorScheme="dark">
      <App />
    </MantineProvider>
  </StrictMode>,
)
