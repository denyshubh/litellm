import React from "react";
import { Text } from "@tremor/react";
import VectorStoreSelector from "../vector_store_management/VectorStoreSelector";

interface PremiumVectorStoreSelectorProps {
  onChange: (values: string[]) => void;
  value: string[];
  accessToken: string;
  placeholder?: string;
  premiumUser?: boolean;
}

export function PremiumVectorStoreSelector({
  onChange,
  value,
  accessToken,
  placeholder = "Select vector stores",
  premiumUser = false,
}: PremiumVectorStoreSelectorProps) {
  // Custom enterprise module enabled - always show full functionality
  return <VectorStoreSelector onChange={onChange} value={value} accessToken={accessToken} placeholder={placeholder} />;
}

export default PremiumVectorStoreSelector;
