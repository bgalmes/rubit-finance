// Friendly aliases over the types generated from the API's OpenAPI schema
// (`pnpm gen:api` regenerates openapi.d.ts).
import type { components } from './openapi'

type Schemas = components['schemas']

export type Mortgage = Schemas['MortgageOut']
export type MortgageDetail = Schemas['MortgageDetailOut']
export type AmortizationRow = Schemas['AmortizationRowOut']
export type Amortization = Schemas['AmortizationOut']
export type AmortizationInput = Schemas['AmortizationIn']
export type AmortizationType = Schemas['AmortizationType']
export type Comparison = Schemas['ComparisonOut']
export type PurchaseMortgageInput = Schemas['PurchaseMortgageIn']
export type LoanMortgageInput = Schemas['LoanMortgageIn']
export type MortgageInput = PurchaseMortgageInput | LoanMortgageInput
export type MortgageMode = Schemas['MortgageMode']
export type PaymentFrequency = Schemas['PaymentFrequency']
export type Portfolio = Schemas['PortfolioOut']
export type Holding = Schemas['HoldingOut']
export type Order = Schemas['OrderOut']
export type OrderInput = Schemas['OrderIn']
export type OrderUpdateInput = Schemas['OrderUpdateIn']
export type OrderSide = Schemas['OrderSide']
export type FxRate = Schemas['FxRateOut']
export type AssetQuote = Schemas['QuoteOut']
export type AssetMatch = Schemas['AssetMatchOut']
export type AssetType = Schemas['AssetType']
export type ImportPreview = Schemas['ImportPreviewOut']
export type ImportProduct = Schemas['ImportProductOut']
export type ImportResult = Schemas['ImportResultOut']
export type ImportChoiceInput = Schemas['ImportChoiceIn']
export type ImportAction = Schemas['ImportAction']
export type ImportWarningKind = Schemas['TradeWarningKind']
