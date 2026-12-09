import { cloneElement, isValidElement, type ReactElement } from "react"

// jsdom não mede layout: o ResponsiveContainer ficaria com largura 0 e nada seria desenhado.
export function comContainerFixo<T extends object>(recharts: T): T {
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      isValidElement(children)
        ? cloneElement(children as ReactElement<{ width?: number; height?: number }>, { width: 640, height: 300 })
        : null,
  }
}
