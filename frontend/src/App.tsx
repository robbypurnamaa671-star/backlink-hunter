import { Route, Routes } from "react-router-dom"
import { Layout } from "@/components/layout"
import Dashboard from "@/pages/Dashboard"
import Domains from "@/pages/Domains"
import DomainDetailPage from "@/pages/DomainDetail"
import Opportunities from "@/pages/Opportunities"
import Discovery from "@/pages/Discovery"
import Backlinks from "@/pages/Backlinks"
import ActivityPage from "@/pages/Activity"
import Projects from "@/pages/Projects"
import SettingsPage from "@/pages/Settings"

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/domains" element={<Domains />} />
        <Route path="/domains/:id" element={<DomainDetailPage />} />
        <Route path="/opportunities" element={<Opportunities />} />
        <Route path="/discovery" element={<Discovery />} />
        <Route path="/backlinks" element={<Backlinks />} />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="/projects" element={<Projects />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Dashboard />} />
      </Routes>
    </Layout>
  )
}
