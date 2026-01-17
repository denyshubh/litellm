import React from "react";
import { Text } from "@tremor/react";
import MCPServerSelector from "../mcp_server_management/MCPServerSelector";

interface PremiumMCPSelectorProps {
  onChange: (value: { servers: string[]; accessGroups: string[] }) => void;
  value: { servers: string[]; accessGroups: string[] };
  accessToken: string;
  placeholder?: string;
  premiumUser?: boolean;
}

export function PremiumMCPSelector({
  onChange,
  value,
  accessToken,
  placeholder = "Select MCP servers",
  premiumUser = false,
}: PremiumMCPSelectorProps) {
  // Custom enterprise module enabled - always show full functionality
  return <MCPServerSelector onChange={onChange} value={value} accessToken={accessToken} placeholder={placeholder} />;
}

export default PremiumMCPSelector;
