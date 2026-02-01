type ErrorWithResponse = {
  response?: {
    data?: {
      message?: string;
    };
  };
};

export function getErrorMessage(error: unknown, fallback = "Unknown error"): string {
  if (error && typeof error === "object") {
    const responseMessage = (error as ErrorWithResponse).response?.data?.message;
    if (responseMessage) return responseMessage;

    if ("message" in error && typeof (error as { message?: unknown }).message === "string") {
      return (error as { message: string }).message;
    }
  }

  if (typeof error === "string") {
    return error;
  }

  return fallback;
}
