// state.js - Global state management

export const state = {
  ME: {},
  currentFinanciamientos: [],
  currentBeneficiarios: [],
  currentUsuarios: [],
  currentRecuperacion: [],
  finPage: 1,
  benPage: 1,
  solPage: 1,
  recDetalleFinId: null,
  chartRecInstance: null,
  currentReporteData: null,
  abLastField: 'bs',
  searchDebounce: {
    fin: null,
    ben: null,
    rec: null,
    mot: null,
    sol: null
  }
};

export function setME(user) {
  state.ME = user;
}

export function getME() {
  return state.ME;
}

export function setFinPage(p) {
  state.finPage = p;
}

export function getFinPage() {
  return state.finPage;
}