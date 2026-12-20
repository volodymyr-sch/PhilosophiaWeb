const AUTHOR_SLUGS = [
  'aristotle',
  'arthur-schopenhauer',
  'baruch-spinoza',
  'confucius',
  'david-hume',
  'epictetus',
  'friedrich-nietzsche',
  'immanuel-kant',
  'lao-tzu',
  'marcus-aurelius',
  'plato',
  'rene-descartes',
  'seneca-the-younger',
  'socrates',
  'soren-kierkegaard',
];

export default {
  async fetch(request, env) {
    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Method Not Allowed', { status: 405 });
    }

    const url = new URL(request.url);
    const { pathname } = url;

    if (url.protocol === 'http:') {
      const httpsUrl = new URL(url);
      httpsUrl.protocol = 'https:';
      return Response.redirect(httpsUrl.toString(), 301);
    }

    if (pathname === '/index.html' || pathname.endsWith('/index.html')) {
      const cleanUrl = new URL(url);
      cleanUrl.pathname = pathname.slice(0, -'index.html'.length);
      return Response.redirect(cleanUrl.toString(), 301);
    }

    if (pathname.startsWith('/quotes/') && pathname !== '/quotes/') {
      const slug = pathname.slice('/quotes/'.length).replace(/\.html$/, '');
      const author = AUTHOR_SLUGS.find((a) => slug === a || slug.startsWith(`${a}-`));
      if (author) {
        const target = new URL(url);
        target.pathname = `/philosophers/${author}.html`;
        target.search = '';
        return Response.redirect(target.toString(), 301);
      }
    }

    if (pathname.endsWith('/')) {
      const indexUrl = new URL(url);
      indexUrl.pathname = `${pathname}index.html`;
      const res = await env.ASSETS.fetch(new Request(indexUrl, request));
      if (res.status !== 404) return res;
      return new Response('Not Found', { status: 404 });
    }

    // Serve real .html pages through the Worker so Workers Telemetry logs them.
    if (pathname.endsWith('.html')) {
      const res = await env.ASSETS.fetch(request);
      if (res.status !== 404) return res;
      return new Response('Not Found', { status: 404 });
    }

    const lastSegment = pathname.slice(pathname.lastIndexOf('/') + 1);
    if (!lastSegment.includes('.')) {
      const htmlUrl = new URL(url);
      htmlUrl.pathname = `${pathname}.html`;
      const htmlRes = await env.ASSETS.fetch(new Request(htmlUrl, { method: 'HEAD' }));
      if (htmlRes.status !== 404) {
        return Response.redirect(htmlUrl.toString(), 301);
      }

      const dirIndexUrl = new URL(url);
      dirIndexUrl.pathname = `${pathname}/index.html`;
      const dirRes = await env.ASSETS.fetch(new Request(dirIndexUrl, { method: 'HEAD' }));
      if (dirRes.status !== 404) {
        const redirectUrl = new URL(url);
        redirectUrl.pathname = `${pathname}/`;
        return Response.redirect(redirectUrl.toString(), 301);
      }
    }

    return new Response('Not Found', { status: 404 });
  },
};
