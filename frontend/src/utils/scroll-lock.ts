let count = 0;
let savedOverflow = '';

export function lockBodyScroll() {
  if (count === 0) {
    savedOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
  }
  count += 1;
  let released = false;
  return () => {
    if (released) return;
    released = true;
    count -= 1;
    if (count === 0) document.body.style.overflow = savedOverflow;
  };
}
