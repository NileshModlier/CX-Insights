import { Architecture } from "@/components/architecture";
import { Evidence } from "@/components/evidence";
import { Footer } from "@/components/footer";
import { Header } from "@/components/header";
import { Hero } from "@/components/hero";
import { Problem } from "@/components/problem";

export default function Home() {
  return (
    <>
      <Header />
      <main>
        <Hero />
        <Problem />
        <Architecture />
        <Evidence />
      </main>
      <Footer />
    </>
  );
}
