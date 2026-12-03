// 2026-12-03 程式碼整理（業主決定）：「這欄有沒有填字」共用一份。
// null／undefined 算沒填；其他值轉成文字、去掉前後空白後不是空的才算有填（所以空清單 [] 也算沒填）。
// 和 format.js 的 filled() 不同：那一份把任何不是字串的值（包括 []）都當成有填，兩者不可互換。
// 這個檔不引用任何其他模組：propertyOriginal.js 會被 node 直接載入做金額比對。
export function hasText(value) {
  return value != null && String(value).trim() !== ''
}
