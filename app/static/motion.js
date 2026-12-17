// Progressive enhancement: content is visible without JS and with reduced motion.
if (!matchMedia('(prefers-reduced-motion: reduce)').matches && 'IntersectionObserver' in window) {
  const items = document.querySelectorAll('.reveal');
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      entry.target.animate([{opacity: .45, transform: 'translateY(18px)'}, {opacity: 1, transform: 'translateY(0)'}], {duration: 620, easing: 'cubic-bezier(.2,.7,.3,1)'});
      observer.unobserve(entry.target);
    }
  }, {threshold: .12});
  items.forEach(item => observer.observe(item));
}
