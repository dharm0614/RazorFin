let openSearchOnMain = false;

export function setOpenSearchOnMain(): void {
  openSearchOnMain = true;
}

export function consumeOpenSearchOnMain(): boolean {
  const value = openSearchOnMain;
  openSearchOnMain = false;
  return value;
}
