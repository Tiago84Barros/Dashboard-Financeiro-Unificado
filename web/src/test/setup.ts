import { configure } from "@testing-library/react"
import "@testing-library/jest-dom/vitest"

// O CI roda a suíte inteira em paralelo e, sob carga, a tela pode levar mais
// de 1 s para reagir: o padrão de 1 s do findBy/waitFor derrubava testes ao
// acaso (ex.: a mensagem "gravado" do editor do Controle Financeiro).
configure({ asyncUtilTimeout: 4000 })
